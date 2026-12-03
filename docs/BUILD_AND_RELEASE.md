# Windows build and release

1. Install Python 3.11 or newer on a Windows 10/11 development machine.
2. Open PowerShell in the repository folder.
3. Run `Set-ExecutionPolicy -Scope Process Bypass` if PowerShell blocks the local script.
4. Run `./build_windows.ps1`.
5. Test `dist/AlOmdaPOS/AlOmdaPOS.exe` on the target PC.
6. Confirm first launch, PIN change, opening cash, sale, expense, close session, report, backup and restore.
7. Keep the SQLite database in the user's local application data folder. Do not distribute a live database containing real customer/business records.

The executable has not been built or validated by this repository change. Build and test it on Windows before handing it to the restaurant.
