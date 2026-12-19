#include <windows.h>
#include <wchar.h>
int WINAPI wWinMain(HINSTANCE inst,HINSTANCE prev,PWSTR args,int show) {
    wchar_t dir[32768], py[32768], cmd[]=L"\"pythonw.exe\" -B \"app\\studio.py\"";
    if(!GetModuleFileNameW(NULL,dir,32768))return 1;
    wchar_t *sep=wcsrchr(dir,L'\\');
    if(!sep)return 1;
    *sep=L'\0';
    if(wcslen(dir)>32680)return 1;
    wcscpy(py,dir); wcscat(py,L"\\runtime\\pythonw.exe");
    STARTUPINFOW si={0};si.cb=sizeof(si);
    PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(py,cmd,NULL,NULL,FALSE,0,NULL,dir,&si,&pi)){
        MessageBoxW(NULL,L"Extract the entire ZIP folder before starting EPG Masque.",L"EPG Masque",MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);CloseHandle(pi.hProcess);return 0;
}
