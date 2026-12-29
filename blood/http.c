#include "native.h"
#include <winhttp.h>

typedef struct {
    uint64_t id;
    bool google;
    wchar_t *path;
} Request;

static DWORD WINAPI fetch_worker(void *context) {
    Request *q = context;
    HINTERNET session = WinHttpOpen(L"YamliBlood/0.2",WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,NULL,NULL,0);
    HINTERNET host = NULL, request = NULL;
    char data[32768];
    DWORD status = 0, size = sizeof(status), length = 0, n = 0;
    if (!session) goto done;
    WinHttpSetTimeouts(session,1500,1500,1500,1500);
    host = WinHttpConnect(session,q->google ? L"inputtools.google.com" : L"api.yamli.com",
                          INTERNET_DEFAULT_HTTPS_PORT,0);
    if (!host) goto done;
    request = WinHttpOpenRequest(host,L"GET",q->path,NULL,
        q->google ? NULL : L"https://www.yamli.com/clavier-arabe/",NULL,WINHTTP_FLAG_SECURE);
    if (!request) goto done;
    DWORD disable = WINHTTP_DISABLE_REDIRECTS | WINHTTP_DISABLE_COOKIES;
    if (!WinHttpSetOption(request,WINHTTP_OPTION_DISABLE_FEATURE,&disable,sizeof(disable)) ||
        !WinHttpSendRequest(request,NULL,0,NULL,0,0,0) || !WinHttpReceiveResponse(request,NULL) ||
        !WinHttpQueryHeaders(request,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,NULL,&status,&size,NULL)
        || status!=200) goto done;
    while (length<sizeof(data)) {
        if (!WinHttpReadData(request,data+length,sizeof(data)-length,&n)) { length=0; break; }
        if (!n) break;
        length+=n;
    }
done:
    if (length && length<sizeof(data)) enqueue(q->id,data,length);
    else enqueue(q->id,"{}",2);
    if (request) WinHttpCloseHandle(request);
    if (host) WinHttpCloseHandle(host);
    if (session) WinHttpCloseHandle(session);
    free(q->path);
    free(q);
    return 0;
}

bool yamli_fetch(uint64_t id, bool google, const char *path, size_t size) {
    if (size>512) return false;
    if (smoke) {
        static const char fixture[] = "[\"SUCCESS\",[[\"salam\",[\"\\u0633\\u0627\\u0644\\u0645\"]]]]";
        if (google) enqueue(id,fixture,sizeof(fixture)-1);
        else enqueue(id,"{}",2);
        return true;
    }
    Request *q = calloc(1,sizeof(Request));
    if (!q) return false;
    q->id = id;
    q->google = google;
    q->path = wide(path,size);
    if (q->path && QueueUserWorkItem(fetch_worker,q,WT_EXECUTEDEFAULT)) {
        SetTimer(window,2,3000,NULL);
        return true;
    }
    free(q->path);
    free(q);
    return false;
}
