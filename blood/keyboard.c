#include "native.h"
#include <UIAutomationClient.h>

extern unsigned yamli_key(unsigned chord, unsigned character, unsigned toggle, unsigned editor);
extern uint64_t yamli_candidates(const char *word,size_t len,char *output,size_t capacity);
static HHOOK keyboard, mouse;
static IUIAutomation *automation;
static HWND popup, target, focus;
static HFONT font;
static char word[96];
static size_t used;
static bool verified, held[256], overflow;
static wchar_t *items[9], *list;
static int count;
enum { CELL = 126, HEIGHT = 44 };

void clear_word(void) {
    SecureZeroMemory(word,sizeof(word));
    used = count = 0;
    target = focus = NULL;
    verified = overflow = false;
    free(list);
    list = NULL;
    if (popup && IsWindowVisible(popup)) ShowWindow(popup,SW_HIDE);
}

static bool excluded(HWND hwnd) {
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd,&pid);
    if (!pid || pid == GetCurrentProcessId()) return true;
    HANDLE process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,pid);
    if (!process) return true;
    wchar_t path[1024];
    DWORD length = ARRAYSIZE(path);
    BOOL ok = QueryFullProcessImageNameW(process,0,path,&length);
    CloseHandle(process);
    if (!ok) return true;
    static const wchar_t *skip[] = { L"1password.exe", L"keepass.exe", L"keepassxc.exe",
        L"bitwarden.exe", L"lastpass.exe", L"enpass.exe", L"dashlane.exe", L"credentialuibroker.exe" };
    for (size_t i=0;i<ARRAYSIZE(skip);i++)
        if (!_wcsicmp(PathFindFileNameW(path),skip[i])) return true;
    return false;
}

static HWND current_focus(HWND hwnd, GUITHREADINFO *info) {
    info->cbSize = sizeof(*info);
    if (!hwnd || hwnd == window || !GetGUIThreadInfo(GetWindowThreadProcessId(hwnd,NULL),info)) return NULL;
    HWND control = info->hwndFocus;
    wchar_t cls[128];
    if (!control || !GetClassNameW(control,cls,128)) return NULL;
    if (StrStrIW(cls,L"Edit") && (GetWindowLongPtrW(control,GWL_STYLE) & ES_PASSWORD)) return NULL;
    return control;
}

static bool safe_field(void) {
    IUIAutomationElement *element = NULL;
    BOOL password = TRUE;
    if (automation && SUCCEEDED(IUIAutomation_GetFocusedElement(automation,&element)) && element) {
        HRESULT hr = IUIAutomationElement_get_CurrentIsPassword(element,&password);
        IUIAutomationElement_Release(element);
        return SUCCEEDED(hr) && !password;
    }
    return false;
}

static LRESULT CALLBACK paint(HWND hwnd,UINT msg,WPARAM w,LPARAM l) {
    if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    if (msg == WM_LBUTTONDOWN) {
        PostMessageW(window,CHOOSE,LOWORD(l)/CELL,0);
        return 0;
    }
    if (msg != WM_PAINT) return DefWindowProcW(hwnd,msg,w,l);
    PAINTSTRUCT ps;
    HDC dc = BeginPaint(hwnd,&ps);
    HGDIOBJ old = SelectObject(dc,font);
    SetBkMode(dc,TRANSPARENT);
    for (int i=0;i<count;i++) {
        RECT r = {i*CELL,0,(i+1)*CELL,HEIGHT};
        SetDCBrushColor(dc,i ? (light ? RGB(243,246,248) : RGB(22,29,37)) : RGB(11,114,86));
        FillRect(dc,&r,GetStockObject(DC_BRUSH));
        SetTextColor(dc,i && light ? RGB(25,33,40) : RGB(255,255,255));
        wchar_t label[2] = {L'1'+i,0};
        r.left += 8;
        DrawTextW(dc,label,1,&r,DT_VCENTER|DT_SINGLELINE);
        r.left += 16;
        r.right -= 5;
        DrawTextW(dc,items[i],-1,&r,DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_RTLREADING|DT_END_ELLIPSIS);
    }
    SelectObject(dc,old);
    EndPaint(hwnd,&ps);
    return 0;
}

// COM queries happen outside the low-level callback. Unknown focus fails closed.
static void rank_word(void) {
    char out[1024];
    size_t n = yamli_candidates(word,used,out,sizeof(out));
    free(list);
    list = wide(out,n);
    count = 0;
    wchar_t *ctx = NULL;
    if (list) {
        for (wchar_t *p=wcstok_s(list,L"\n",&ctx);p && count<9;p=wcstok_s(NULL,L"\n",&ctx))
            items[count++] = p;
    }
}

void preview_word(void) {
    if (!used || overflow) return;
    HWND before = focus;
    bool safe = verified || safe_field();
    GUITHREADINFO info = {0};
    if (!safe || !used || !focus || focus!=before || target!=GetForegroundWindow() ||
        current_focus(target,&info)!=focus) { clear_word(); return; }
    verified = true;
    rank_word();
    if (!overlay || !count) { ShowWindow(popup,SW_HIDE); return; }
    POINT pt = {info.rcCaret.left,info.rcCaret.bottom+5};
    if (!info.hwndCaret || !ClientToScreen(info.hwndCaret,&pt)) {
        GetCursorPos(&pt);
        pt.y += 22;
    }
    MONITORINFO mi = {.cbSize=sizeof(mi)};
    GetMonitorInfoW(MonitorFromPoint(pt,MONITOR_DEFAULTTONEAREST),&mi);
    int width = CELL*count;
    pt.x = max(mi.rcWork.left,min(pt.x,mi.rcWork.right-width));
    if (pt.y+HEIGHT > mi.rcWork.bottom) pt.y -= HEIGHT+52;
    SetWindowPos(popup,HWND_TOPMOST,pt.x,pt.y,width,HEIGHT,SWP_NOACTIVATE|SWP_SHOWWINDOW);
    InvalidateRect(popup,NULL,FALSE);
}

static void pair(INPUT *keys, unsigned *n, WORD vk, WORD ch) {
    INPUT key = {.type=INPUT_KEYBOARD,.ki={.wVk=vk,.wScan=ch,.dwFlags=vk ? 0 : KEYEVENTF_UNICODE}};
    keys[(*n)++] = key;
    key.ki.dwFlags |= KEYEVENTF_KEYUP;
    keys[(*n)++] = key;
}

bool choose(unsigned index) {
    // A fast Space can arrive before the last queued preview is painted.
    if (verified && used && !count) rank_word();
    GUITHREADINFO info = {0};
    if (!verified || index>=(unsigned)count || target!=GetForegroundWindow() || !focus ||
        current_focus(target,&info)!=focus) { clear_word(); return false; }
    INPUT keys[644];
    unsigned n = 0;
    if (used+wcslen(items[index])+1>320) { clear_word(); return false; }
    // Alt+Backspace is Undo in many editors. Release the selector modifier
    // for this one atomic batch, then restore it for the physical key-up.
    WORD alt = (GetAsyncKeyState(VK_RMENU)&0x8000) ? VK_RMENU : VK_LMENU;
    bool selecting = (GetAsyncKeyState(VK_MENU)&0x8000)!=0;
    if (selecting) keys[n++] = (INPUT){.type=INPUT_KEYBOARD,.ki={.wVk=alt,.dwFlags=KEYEVENTF_KEYUP}};
    for (size_t i=0;i<used;i++) pair(keys,&n,VK_BACK,0);
    for (const wchar_t *p=items[index];*p;p++) pair(keys,&n,0,*p);
    pair(keys,&n,0,L' ');
    if (selecting) keys[n++] = (INPUT){.type=INPUT_KEYBOARD,.ki={.wVk=alt}};
    clear_word();
    return SendInput(n,keys,sizeof(INPUT))!=0;
}

static bool down(int key) { return (GetAsyncKeyState(key)&0x8000)!=0; }

static LRESULT CALLBACK on_key(int code, WPARAM msg, LPARAM arg) {
    KBDLLHOOKSTRUCT *event = (KBDLLHOOKSTRUCT *)arg;
    if (code<0 || (event->flags&LLKHF_INJECTED) || event->vkCode>=256) goto pass;
    UINT vk = event->vkCode;
    if (msg==WM_KEYUP || msg==WM_SYSKEYUP) {
        if (held[vk]) { held[vk]=false; return 1; }
        goto pass;
    }
    if (held[vk]) return 1;
    UINT key = vk;
    if (vk==VK_LSHIFT || vk==VK_RSHIFT) key=VK_SHIFT;
    if (vk==VK_LMENU || vk==VK_RMENU) key=VK_MENU;
    if (vk==VK_LCONTROL || vk==VK_RCONTROL) key=VK_CONTROL;
    bool shift = down(VK_SHIFT) || key==VK_SHIFT;
    UINT chord = key | ((down(VK_CONTROL)||key==VK_CONTROL)<<8) | ((down(VK_MENU)||key==VK_MENU)<<9)
        | (shift<<10) | ((down(VK_LWIN)||down(VK_RWIN))<<11);
    UINT action = yamli_key(chord,0,toggle_key,editor_key);
    if (action==4 || action==5) {
        held[vk]=true;
        PostMessageW(window,action==4 ? TOGGLE : OPEN,1,0);
        return 1;
    }
    if (!enabled || action==1) goto pass;
    HWND hwnd = GetForegroundWindow();
    GUITHREADINFO info = {0};
    HWND field = current_focus(hwnd,&info);
    if (!field || target!=hwnd || focus!=field) clear_word();
    if (!field) goto pass;
    if (action==3 || action>=11) {
        if (choose(action==3 ? 0 : action-11)) { held[vk]=true; return 1; }
        goto pass;
    }
    if (action==2) {
        if (overflow) goto pass;
        if (used && --used) {
            word[used]=0;
            count=0;
            PostMessageW(window,PREVIEW,0,0);
        } else clear_word();
        goto pass;
    }
    BYTE state[256]={0};
    state[VK_SHIFT] = shift ? 128 : 0;
    wchar_t chars[4]={0};
    HKL layout = GetKeyboardLayout(GetWindowThreadProcessId(hwnd,NULL));
    if (ToUnicodeEx(vk,event->scanCode,state,chars,4,4,layout)==1)
        action = yamli_key(chord,chars[0],toggle_key,editor_key);
    if (action<32 || (action==39 && !used)) { clear_word(); goto pass; }
    if (overflow) goto pass;
    if (!used && excluded(hwnd)) goto pass;
    if (used==sizeof(word)-1) { clear_word(); overflow=true; target=hwnd; focus=field; goto pass; }
    target=hwnd;
    focus=field;
    word[used++]=(char)action;
    count=0;
    PostMessageW(window,PREVIEW,0,0);
pass:
    return CallNextHookEx(NULL,code,msg,arg);
}

static LRESULT CALLBACK on_mouse(int code,WPARAM msg,LPARAM arg) {
    if (code>=0 && used && (msg==WM_LBUTTONDOWN || msg==WM_RBUTTONDOWN || msg==WM_MBUTTONDOWN)) {
        RECT r;
        if (!IsWindowVisible(popup) || !GetWindowRect(popup,&r) ||
            !PtInRect(&r,((MSLLHOOKSTRUCT *)arg)->pt)) clear_word();
    }
    return CallNextHookEx(NULL,code,msg,arg);
}

bool input_start(void) {
    HINSTANCE module = GetModuleHandleW(NULL);
    WNDCLASSW cls = {.hInstance=module,.lpfnWndProc=paint,.lpszClassName=L"YamliBlood.Candidates",
        .hCursor=LoadCursorW(NULL,IDC_HAND)};
    RegisterClassW(&cls);
    popup = CreateWindowExW(WS_EX_TOPMOST|WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW,cls.lpszClassName,L"",
        WS_POPUP,0,0,0,0,NULL,NULL,module,NULL);
    font = CreateFontW(-20,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
    if (FAILED(CoCreateInstance(&CLSID_CUIAutomation,NULL,CLSCTX_INPROC_SERVER,
        &IID_IUIAutomation,(void **)&automation))) return false;
    keyboard = SetWindowsHookExW(WH_KEYBOARD_LL,on_key,module,0);
    mouse = SetWindowsHookExW(WH_MOUSE_LL,on_mouse,module,0);
    return popup && keyboard && mouse;
}

// Exercise the same C/Blood boundary as the keyboard without installing hooks.
bool input_probe(void) {
    const char *sample = "salam";
    for (int i=0;sample[i];i++) {
        unsigned action = yamli_key(sample[i]-32,sample[i],0x120,0x259);
        if (action!=(unsigned)sample[i]) return false;
        word[used++]=(char)action;
    }
    rank_word();
    bool ok = count==3 && !wcscmp(items[0],L"\u0633\u0644\u0627\u0645") &&
              yamli_key(VK_SPACE,0,0x120,0x259)==3;
    clear_word();
    return ok;
}

void input_stop(void) {
    UnhookWindowsHookEx(keyboard);
    UnhookWindowsHookEx(mouse);
    clear_word();
    DestroyWindow(popup);
    DeleteObject(font);
    IUIAutomation_Release(automation);
}
