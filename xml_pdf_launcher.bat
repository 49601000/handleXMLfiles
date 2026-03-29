@echo off
setlocal
chcp 65001 >nul 2>&1
:: ============================================================
::  e-Gov XML → PDF 変換ツール 起動スクリプト
::  ダブルクリックするだけでブラウザUIが開きます
::  外部ツール不要（wkhtmltopdf不使用）
:: ============================================================
set "SCRIPT_DIR=%~dp0"
set "APP_SCRIPT=%SCRIPT_DIR%xml_pdf_app.py"
:: ── Python チェック ──────────────────────────────────────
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
echo [エラー] Python が見つかりません。
echo Python 3.x をインストールしてください。
echo https://www.python.org/downloads/
echo.
echo ※ インストール時に「Add Python to PATH」にチェックを入れてください。
pause
exit /b 1
:py_ok
:: ── アプリ本体チェック ───────────────────────────────────
if not exist "%APP_SCRIPT%" (
    echo [エラー] xml_pdf_app.py が見つかりません。
    echo このBATファイルと同じフォルダに xml_pdf_app.py を置いてください。
    pause
    exit /b 1
)
:: ── reportlab インストール確認 ───────────────────────────
%PY% -c "import reportlab" >nul 2>&1
if errorlevel 1 (
    echo reportlab が見つかりません。インストールします...
    %PY% -m pip install reportlab --quiet
    if errorlevel 1 (
        echo [エラー] reportlab のインストールに失敗しました。
        echo 手動で以下を実行してください:
        echo   pip install reportlab
        pause
        exit /b 1
    )
    echo reportlab のインストール完了。
)
:: ── 既存サーバーを終了（ポート5963を使用中のプロセスをKill） ────
echo 既存のサーバーを確認中...
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":5963 "') do (
    if not "%%a"=="0" (
        echo 旧プロセス PID=%%a を終了します...
        taskkill /f /pid %%a >nul 2>&1
    )
)
timeout /t 1 /nobreak >nul
:: ── アプリ起動 ───────────────────────────────────────────
echo ============================================================
echo  e-Gov XML → PDF 変換ツール
echo  ブラウザが自動で開きます...
echo  終了するにはこのウィンドウを閉じてください
echo ============================================================
echo.
start "XML-PDF変換サーバー" /min %PY% "%APP_SCRIPT%"
timeout /t 2 /nobreak >nul
start "" "http://localhost:5963"
endlocal