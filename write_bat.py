import os

bat_content = """\
@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
set "PY_SCRIPT=%SCRIPT_DIR%xml_to_pdf.py"
set "APP_SCRIPT=%SCRIPT_DIR%xml_pdf_app.py"
set "SUCCESS=0"
set "FAIL=0"

echo ============================================================
echo  e-Gov XML to PDF Converter
echo ============================================================
echo.

if not exist "%PY_SCRIPT%" (
    echo [ERROR] xml_to_pdf.py not found.
    echo Place xml_to_pdf.py in the same folder as this BAT.
    echo.
    pause
    exit /b 1
)
if not exist "%APP_SCRIPT%" (
    echo [ERROR] xml_pdf_app.py not found.
    echo Place xml_pdf_app.py in the same folder as this BAT.
    echo.
    pause
    exit /b 1
)

set "PY="
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    goto :py_ok
)
py --version >nul 2>&1
if not errorlevel 1 (
    set "PY=py"
    goto :py_ok
)
echo [ERROR] Python not found. Install Python 3.x from https://www.python.org/
pause
exit /b 1
:py_ok

%PY% -c "import reportlab" >nul 2>&1
if errorlevel 1 (
    echo Installing reportlab...
    %PY% -m pip install reportlab --quiet
    if errorlevel 1 (
        echo [ERROR] Failed to install reportlab.
        echo Please run: pip install reportlab
        pause
        exit /b 1
    )
    echo reportlab installed OK.
)

echo Python: %PY%
echo.

if "%~1"=="" (
    echo Target: %SCRIPT_DIR%*.xml
    echo.
    set "FOUND=0"
    for %%f in ("%SCRIPT_DIR%*.xml") do (
        set "FOUND=1"
        call :convert_file "%%f"
    )
    if "!FOUND!"=="0" (
        echo No XML files found. Drop XML files onto this BAT or place them here.
    )
) else (
    :loop
    if "%~1"=="" goto :done_loop
    for %%f in ("%~1") do call :convert_file "%%f"
    shift
    goto :loop
    :done_loop
)

echo.
echo ============================================================
echo  Result: OK=%SUCCESS%  FAIL=%FAIL%
echo ============================================================
echo.
if %FAIL% GTR 0 (
    echo [!] Some files failed. Check error messages above.
)
pause
exit /b 0

:convert_file
set "XML_FILE=%~1"
set "XML_DIR=%~dp1"
set "XML_NAME=%~n1"
set "OUT_PDF=%XML_DIR%%XML_NAME%.pdf"
echo Converting: %~nx1
echo   -^> %OUT_PDF%
%PY% "%PY_SCRIPT%" "%XML_FILE%" "%OUT_PDF%"
if errorlevel 1 (
    echo   [FAIL]
    set /a FAIL+=1
) else (
    echo   [OK]
    set /a SUCCESS+=1
)
echo.
goto :eof
"""

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xml_to_pdf.bat")
with open(out_path, "w", encoding="utf-8", newline="\r\n") as f:
    f.write(bat_content)
print(f"Written: {out_path}")
