#pragma once
#define UNICODE
#define _UNICODE
#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <wchar.h>

enum { TRAY = WM_APP + 1, OPEN, TOGGLE, PREVIEW, WAKE, CHOOSE, RESET_WORD };
extern HWND window;
extern bool smoke, enabled, light, overlay, sound;
extern unsigned toggle_key, editor_key;

wchar_t *wide(const char *bytes, size_t size);
void enqueue(uint64_t job, const char *data, size_t len);
void fatal(const wchar_t *message);
void web_start(void);
void web_resize(void);
void web_focus(void);
void web_stop(void);
void web_settings(void);
void web_inline_status(bool active);
bool input_start(void);
bool input_probe(void);
void input_stop(void);
void clear_word(void);
void preview_word(void);
bool choose(unsigned index);
