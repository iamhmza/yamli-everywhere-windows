#include "native.h"

HWND window;
bool smoke, enabled, light, overlay, sound;
unsigned toggle_key, editor_key;
static HWND previous;
static DWORD previous_pid;
static NOTIFYICONDATAW tray;
static UINT taskbar;
static HANDLE instance;

static const wchar_t class_name[] = L"YamliBlood.Clavier";

void fatal(const wchar_t *message) {
    if (!smoke) MessageBoxW(window, message, L"Yamli Everywhere (Blood)", MB_ICONERROR);
    ExitProcess(2);
}

wchar_t *wide(const char *bytes, size_t size) {
    if (!size || size > INT_MAX) return NULL;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes, (int)size, NULL, 0);
    wchar_t *out = n ? calloc(n + 1, sizeof(wchar_t)) : NULL;
    if (out) MultiByteToWideChar(CP_UTF8, 0, bytes, (int)size, out, n);
    return out;
}

// Only the Blood main loop owns application state. Worker threads and WebView
// callbacks enqueue bytes, never pointers in externally postable messages.
typedef struct Event {
    struct Event *next;
    uint64_t job;
    size_t len;
    char data[];
} Event;
static SRWLOCK lock = SRWLOCK_INIT;
static Event *head, *tail;

void enqueue(uint64_t job, const char *data, size_t len) {
    if (!len || len > 2097152) return;
    Event *e = calloc(1, sizeof(Event) + len);
    if (!e) return;
    e->job = job;
    e->len = len;
    memcpy(e->data, data, len);
    AcquireSRWLockExclusive(&lock);
    if (tail) tail->next = e;
    else head = e;
    tail = e;
    ReleaseSRWLockExclusive(&lock);
    PostMessageW(window, WAKE, 0, 0);
}

uint64_t yamli_next(char *data, size_t capacity, uint64_t *job) {
    for (;;) {
        AcquireSRWLockExclusive(&lock);
        Event *e = head;
        if (e && !(head = e->next)) tail = NULL;
        ReleaseSRWLockExclusive(&lock);
        if (e) {
            size_t len = e->len;
            *job = e->job;
            if (len <= capacity) memcpy(data, e->data, len);
            free(e);
            if (len <= capacity) return len;
            continue;
        }
        MSG msg;
        if (GetMessageW(&msg, NULL, 0, 0) <= 0) return 0;
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
}

static void remember_target(void) {
    HWND target = GetForegroundWindow();
    if (!target || target == window || target == GetShellWindow()) return;
    wchar_t cls[128] = {0};
    GetClassNameW(target, cls, 128);
    if (wcsstr(cls, L"TrayWnd") || wcsstr(cls, L"Overflow") || !wcscmp(cls,L"Progman")) return;
    previous = target;
    GetWindowThreadProcessId(previous, &previous_pid);
}

static void show_editor(void) {
    clear_word();
    remember_target();
    ShowWindow(window, IsIconic(window) ? SW_RESTORE : SW_SHOW);
    SetForegroundWindow(window);
    web_focus();
}

static void update_tray(DWORD action) {
    wcscpy_s(tray.szTip, ARRAYSIZE(tray.szTip), enabled ?
        L"Yamli Blood — Arabic on" : L"Yamli Blood — Arabic off");
    Shell_NotifyIconW(action, &tray);
}

static void menu(void) {
    POINT pt;
    GetCursorPos(&pt);
    HMENU m = CreatePopupMenu();
    AppendMenuW(m, MF_STRING, 1, L"Open Clavier Arabe");
    AppendMenuW(m, MF_STRING | (enabled ? MF_CHECKED : 0), 2, L"Inline Arabic");
    AppendMenuW(m, MF_STRING, 3, L"Shortcuts && settings");
    AppendMenuW(m, MF_SEPARATOR, 0, NULL);
    AppendMenuW(m, MF_STRING, 4, L"Quit Yamli Blood");
    SetForegroundWindow(window);
    int item = TrackPopupMenu(m, TPM_RETURNCMD | TPM_RIGHTBUTTON, pt.x, pt.y, 0, window, NULL);
    DestroyMenu(m);
    PostMessageW(window, WM_NULL, 0, 0);
    if (item == 1) show_editor();
    if (item == 2) PostMessageW(window, TOGGLE, 0, 0);
    if (item == 3) { show_editor(); web_settings(); }
    if (item == 4) PostQuitMessage(0);
}

static LRESULT CALLBACK window_proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l) {
    if (taskbar && msg == taskbar) { update_tray(NIM_ADD); return 0; }
    switch (msg) {
    case WM_CLOSE: ShowWindow(hwnd, SW_HIDE); return 0;
    case WM_SIZE: web_resize(); return 0;
    case WM_SETFOCUS: web_focus(); return 0;
    case WM_GETMINMAXINFO:
        ((MINMAXINFO *)l)->ptMinTrackSize = (POINT){800,550};
        return 0;
    case WM_DPICHANGED: {
        RECT *r = (RECT *)l;
        SetWindowPos(hwnd,NULL,r->left,r->top,r->right-r->left,r->bottom-r->top,SWP_NOZORDER);
        return 0;
    }
    case WM_TIMER:
        if (smoke) ExitProcess(3);
        if (w==2) { KillTimer(hwnd,2); enqueue(UINT64_MAX,"{}",2); }
        return 0;
    case TRAY:
        if (l == WM_RBUTTONUP) menu();
        if (l == WM_LBUTTONUP) show_editor();
        return 0;
    case OPEN:
        if (w && GetForegroundWindow() == window) ShowWindow(hwnd,SW_HIDE);
        else show_editor();
        return 0;
    case TOGGLE:
        clear_word();
        enabled = !enabled;
        web_inline_status(enabled);
        if (sound) MessageBeep(enabled ? MB_OK : MB_ICONASTERISK);
        tray.uFlags |= NIF_INFO;
        wcscpy_s(tray.szInfo, ARRAYSIZE(tray.szInfo), enabled ? L"Inline Arabic on" : L"Inline Arabic off");
        update_tray(NIM_MODIFY);
        tray.uFlags &= ~NIF_INFO;
        return 0;
    case PREVIEW: preview_word(); return 0;
    case RESET_WORD: clear_word(); return 0;
    case CHOOSE: choose((unsigned)w); return 0;
    }
    return DefWindowProcW(hwnd,msg,w,l);
}

bool yamli_start(bool test) {
    smoke = test;
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    if (!smoke) {
        instance = CreateMutexW(NULL,FALSE,L"Local\\YamliEverywhereSingleInstance");
        if (!instance || GetLastError() == ERROR_ALREADY_EXISTS) {
            HWND existing = FindWindowW(class_name,NULL);
            if (existing) PostMessageW(existing,OPEN,0,0);
            else MessageBoxW(NULL,L"Quit the other Yamli instance from its tray menu first.",
                             L"Yamli Blood", MB_ICONINFORMATION);
            return false;
        }
    }
    if (FAILED(CoInitializeEx(NULL,COINIT_APARTMENTTHREADED))) fatal(L"Could not initialize COM.");
    HINSTANCE module = GetModuleHandleW(NULL);
    WNDCLASSW cls = {.hInstance=module, .lpfnWndProc=window_proc, .lpszClassName=class_name,
        .hIcon=LoadIconW(module,MAKEINTRESOURCEW(1)), .hCursor=LoadCursorW(NULL,IDC_ARROW),
        .hbrBackground=GetStockObject(BLACK_BRUSH)};
    RegisterClassW(&cls);
    RECT work;
    SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0);
    int width = min(work.right-work.left, MulDiv(1030,GetDpiForSystem(),96));
    int height = min(work.bottom-work.top, MulDiv(740,GetDpiForSystem(),96));
    window = CreateWindowExW(0,class_name,L"Yamli Blood — Clavier Arabe",
        WS_POPUP | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU,
        (work.left+work.right-width)/2,(work.top+work.bottom-height)/2,width,height,
        NULL,NULL,module,NULL);
    if (!window) fatal(L"Could not create the Clavier.");
    if (smoke) {
        if (!input_probe()) fatal(L"Inline candidate test failed.");
        SetTimer(window,1,18000,NULL);
    }
    else {
        taskbar = RegisterWindowMessageW(L"TaskbarCreated");
        tray = (NOTIFYICONDATAW){.cbSize=sizeof(tray),.hWnd=window,.uID=1,
            .uFlags=NIF_MESSAGE|NIF_ICON|NIF_TIP,.uCallbackMessage=TRAY,.hIcon=cls.hIcon};
        update_tray(NIM_ADD);
        if (!input_start()) fatal(L"Could not initialize Windows keyboard input.");
    }
    web_start();
    if (!smoke) show_editor();
    return true;
}

void yamli_configure(unsigned toggle, unsigned editor, bool show, bool beep, bool daylight) {
    toggle_key = toggle;
    editor_key = editor;
    overlay = show;
    sound = beep;
    light = daylight;
    clear_word();
}

static bool copy_text(const char *data, size_t size) {
    wchar_t *text = wide(data,size);
    if (!text) return false;
    size_t bytes = (wcslen(text)+1)*sizeof(wchar_t);
    HGLOBAL mem = GlobalAlloc(GMEM_MOVEABLE,bytes);
    void *dst = mem ? GlobalLock(mem) : NULL;
    if (dst) { memcpy(dst,text,bytes); GlobalUnlock(mem); }
    free(text);
    if (dst && OpenClipboard(window)) {
        if (EmptyClipboard() && SetClipboardData(CF_UNICODETEXT,mem)) mem = NULL;
        CloseClipboard();
    }
    if (mem) GlobalFree(mem);
    return dst && !mem;
}

bool yamli_action(unsigned code, const char *data, size_t size) {
    if (smoke) {
        if (code == 7) PostQuitMessage(0);
        return code == 7;
    }
    switch (code) {
    case 1: return copy_text(data,size);
    case 2: {
        DWORD pid = 0;
        if (!previous || !GetWindowThreadProcessId(previous,&pid) || pid != previous_pid ||
            !copy_text(data,size)) return false;
        if (IsIconic(previous)) ShowWindow(previous,SW_RESTORE);
        SetForegroundWindow(previous);
        if (GetForegroundWindow()!=previous) return false;
        INPUT keys[4] = {0};
        for (int i=0;i<4;i++) {
            keys[i].type = INPUT_KEYBOARD;
            keys[i].ki.wVk = (i==0 || i==3) ? VK_CONTROL : 'V';
            keys[i].ki.dwFlags = i>1 ? KEYEVENTF_KEYUP : 0;
        }
        if (SendInput(4,keys,sizeof(INPUT))!=4) return false;
        ShowWindow(window,SW_HIDE);
        return true;
    }
    case 3: ShowWindow(window,SW_MINIMIZE); break;
    case 4: ShowWindow(window,IsZoomed(window) ? SW_RESTORE : SW_MAXIMIZE); break;
    case 5: ShowWindow(window,SW_HIDE); break;
    case 6: ReleaseCapture(); PostMessageW(window,WM_NCLBUTTONDOWN,HTCAPTION,GetMessagePos()); break;
    case 8: PostMessageW(window,TOGGLE,0,0); break;
    case 9: return enabled;
    default: return false;
    }
    return true;
}

void yamli_stop(void) {
    if (!smoke) {
        input_stop();
        Shell_NotifyIconW(NIM_DELETE,&tray);
        CloseHandle(instance);
    }
    web_stop();
    DestroyWindow(window);
    CoUninitialize();
}
