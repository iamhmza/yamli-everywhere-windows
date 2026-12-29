#include "native.h"
#include "build/WebView2.h"

static ICoreWebView2Controller *controller;
static ICoreWebView2 *web;
static wchar_t url[4096];
static bool pending_settings;

// Static COM handlers live for the process lifetime.
#define HANDLER(type, name) \
    static HRESULT STDMETHODCALLTYPE name##_query(type *self, REFIID iid, void **out) { \
        if (!out) return E_POINTER; \
        *out = NULL; \
        if (!IsEqualIID(iid, &IID_IUnknown) && !IsEqualIID(iid, &IID_##type)) return E_NOINTERFACE; \
        *out = self; return S_OK; \
    } \
    static ULONG STDMETHODCALLTYPE name##_ref(type *self) { return 1; } \
    static type##Vtbl name##_vt = {name##_query,name##_ref,name##_ref,name##_invoke}; \
    static type name = {&name##_vt}

void web_resize(void) {
    RECT r;
    if (controller && GetClientRect(window,&r))
        ICoreWebView2Controller_put_Bounds(controller,r);
}

void web_focus(void) {
    if (controller && !smoke)
        ICoreWebView2Controller_MoveFocus(controller,COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
}

void web_settings(void) {
    if (web) ICoreWebView2_ExecuteScript(web,L"window.openSettingsModal?.()",NULL);
    else pending_settings = true;
}

void web_inline_status(bool active) {
    if (web) ICoreWebView2_PostWebMessageAsJson(web,active ? L"[0,true]" : L"[0,false]");
}

void yamli_reply(const char *data, size_t len) {
    wchar_t *json = wide(data,len);
    if (web && json) ICoreWebView2_PostWebMessageAsJson(web,json);
    free(json);
}

static HRESULT STDMETHODCALLTYPE receive_invoke(ICoreWebView2WebMessageReceivedEventHandler *self,
        ICoreWebView2 *sender, ICoreWebView2WebMessageReceivedEventArgs *args) {
    LPWSTR source = NULL, json = NULL;
    ICoreWebView2WebMessageReceivedEventArgs_get_Source(args,&source);
    if (source && !_wcsicmp(source,url) &&
        SUCCEEDED(ICoreWebView2WebMessageReceivedEventArgs_get_WebMessageAsJson(args,&json))) {
        int n = WideCharToMultiByte(CP_UTF8,0,json,-1,NULL,0,NULL,NULL);
        char *buf = n > 1 && n <= 2097153 ? malloc(n) : NULL;
        if (buf) {
            WideCharToMultiByte(CP_UTF8,0,json,-1,buf,n,NULL,NULL);
            enqueue(0,buf,n-1);
            free(buf);
        }
        if (pending_settings) { pending_settings = false; web_settings(); }
    }
    CoTaskMemFree(json);
    CoTaskMemFree(source);
    return S_OK;
}
HANDLER(ICoreWebView2WebMessageReceivedEventHandler,receive);

static HRESULT STDMETHODCALLTYPE navigation_invoke(ICoreWebView2NavigationStartingEventHandler *self,
        ICoreWebView2 *sender, ICoreWebView2NavigationStartingEventArgs *args) {
    LPWSTR uri = NULL;
    ICoreWebView2NavigationStartingEventArgs_get_Uri(args,&uri);
    if (!uri || _wcsicmp(uri,url)) ICoreWebView2NavigationStartingEventArgs_put_Cancel(args,TRUE);
    CoTaskMemFree(uri);
    return S_OK;
}
HANDLER(ICoreWebView2NavigationStartingEventHandler,navigation);

static HRESULT STDMETHODCALLTYPE ready_invoke(ICoreWebView2CreateCoreWebView2ControllerCompletedHandler *self,
        HRESULT hr, ICoreWebView2Controller *result) {
    if (FAILED(hr) || !result) fatal(L"Could not create the WebView2 controller.");
    controller = result;
    ICoreWebView2Controller_AddRef(controller);
    ICoreWebView2Controller_get_CoreWebView2(controller,&web);
    if (!web) fatal(L"Could not start WebView2.");
    ICoreWebView2Settings *settings = NULL;
    if (SUCCEEDED(ICoreWebView2_get_Settings(web,&settings))) {
        ICoreWebView2Settings_put_AreDevToolsEnabled(settings,FALSE);
        ICoreWebView2Settings_put_AreHostObjectsAllowed(settings,FALSE);
        ICoreWebView2Settings_put_IsStatusBarEnabled(settings,FALSE);
        ICoreWebView2Settings_Release(settings);
    }
    EventRegistrationToken token;
    ICoreWebView2_add_NavigationStarting(web,&navigation,&token);
    ICoreWebView2_add_WebMessageReceived(web,&receive,&token);
    web_resize();
    ICoreWebView2Controller_put_IsVisible(controller,TRUE);
    if (FAILED(ICoreWebView2_Navigate(web,url))) fatal(L"Could not open Clavier Arabe.");
    if (GetForegroundWindow() == window) web_focus();
    return S_OK;
}
HANDLER(ICoreWebView2CreateCoreWebView2ControllerCompletedHandler,ready);

static HRESULT STDMETHODCALLTYPE environment_invoke(ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *self,
        HRESULT hr, ICoreWebView2Environment *env) {
    if (FAILED(hr) || !env || FAILED(ICoreWebView2Environment_CreateCoreWebView2Controller(env,window,&ready)))
        fatal(L"Could not initialize WebView2. Check your Edge WebView2 Runtime installation.");
    return S_OK;
}
HANDLER(ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler,environment);

void web_start(void) {
    wchar_t folder[MAX_PATH], path[MAX_PATH], profile[MAX_PATH];
    if (GetModuleFileNameW(NULL,folder,MAX_PATH) >= MAX_PATH || !PathRemoveFileSpecW(folder))
        fatal(L"Move Yamli to a shorter folder path.");
    DWORD length = ARRAYSIZE(url);
    if (!PathCombineW(path,folder,L"clavier.html") || !PathFileExistsW(path) ||
        FAILED(UrlCreateFromPathW(path,url,&length,0))) fatal(L"Missing clavier.html. Extract the complete ZIP.");
    if (smoke) wcscat_s(url,ARRAYSIZE(url),L"?smoke");
    if (!PathCombineW(path,folder,L"WebView2Loader.dll")) fatal(L"WebView2 loader path too long.");
    HMODULE loader = LoadLibraryExW(path,NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    typedef HRESULT (WINAPI *CreateEnv)(PCWSTR,PCWSTR,ICoreWebView2EnvironmentOptions *,
        ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler *);
    CreateEnv create = loader ? (CreateEnv)GetProcAddress(loader,"CreateCoreWebView2EnvironmentWithOptions") : NULL;
    DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA",profile,MAX_PATH);
    if (!n || n>=MAX_PATH || !PathAppendW(profile,smoke ? L"YamliBlood\\Smoke" : L"YamliBlood\\WebView"))
        fatal(L"Cannot locate the WebView2 data folder.");
    if (!create || FAILED(create(NULL,profile,NULL,&environment)))
        fatal(L"Extract WebView2Loader.dll alongside Yamli and install Microsoft Edge WebView2 Runtime.");
}

void web_stop(void) {
    if (web) ICoreWebView2_Release(web);
    if (controller) {
        ICoreWebView2Controller_Close(controller);
        ICoreWebView2Controller_Release(controller);
    }
    web = NULL;
    controller = NULL;
}
