@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1

:: ============================================================
::  e-Gov XML → PDF 変換バッチ
::  使い方:
::    xml_to_pdf.bat                  ← 同フォルダのXMLをすべて変換
::    xml_to_pdf.bat file.xml         ← 指定ファイルを変換
::    xml_to_pdf.bat *.xml            ← ワイルドカード指定
::    XMLファイルをこのBATにドロップ   ← ドラッグ&ドロップ対応
:: ============================================================

set "SCRIPT_DIR=%~dp0"
set "PYTHON_SCRIPT=%SCRIPT_DIR%xml_to_pdf.py"
set "SUCCESS=0"
set "FAIL=0"

echo ============================================================
echo  e-Gov XML → PDF 変換ツール
echo ============================================================
echo.

:: Python スクリプトの存在チェック
if not exist "%PYTHON_SCRIPT%" (
    echo [エラー] xml_to_pdf.py が見つかりません。
    echo 場所: %PYTHON_SCRIPT%
    echo このBATファイルと同じフォルダに xml_to_pdf.py を置いてください。
    echo.
    pause
    exit /b 1
)

:: Python の存在チェック
python --version >nul 2>&1
if errorlevel 1 (
    py --version >nul 2>&1
    if errorlevel 1 (
        echo [エラー] Python が見つかりません。
        echo Python 3.x をインストールしてください。
        echo https://www.python.org/downloads/
        echo.
        pause
        exit /b 1
    )
    set "PY=py"
) else (
    set "PY=python"
)

:: wkhtmltopdf の存在チェック
where wkhtmltopdf >nul 2>&1
if errorlevel 1 (
    echo [エラー] wkhtmltopdf が見つかりません。
    echo 以下からインストールしてください:
    echo https://wkhtmltopdf.org/downloads.html
    echo.
    echo インストール後、PATH を通すか、このBATと同じフォルダに
    echo wkhtmltopdf.exe を置いてください。
    echo.
    pause
    exit /b 1
)

echo [情報] Python: %PY%
echo.

:: ── 変換対象ファイルの決定 ──────────────────────────────
if "%~1"=="" (
    :: 引数なし → 同フォルダのXMLを全部処理
    echo 対象: %SCRIPT_DIR%*.xml
    echo.
    set "FOUND=0"
    for %%f in ("%SCRIPT_DIR%*.xml") do (
        set "FOUND=1"
        call :convert_file "%%f"
    )
    if "!FOUND!"=="0" (
        echo XMLファイルが見つかりませんでした。
        echo このBATファイルと同じフォルダにXMLを置くか、
        echo XMLファイルをこのBATにドラッグ&ドロップしてください。
    )
) else (
    :: 引数あり → 渡されたファイルをすべて処理（複数ドロップ対応）
    :loop
    if "%~1"=="" goto :done_loop
    :: ワイルドカード展開
    for %%f in ("%~1") do (
        call :convert_file "%%f"
    )
    shift
    goto :loop
    :done_loop
)

:: ── 結果サマリー ────────────────────────────────────────
echo.
echo ============================================================
echo  変換結果: 成功 %SUCCESS% 件 / 失敗 %FAIL% 件
echo ============================================================
echo.

if %FAIL% GTR 0 (
    echo [!] 一部のファイルで変換に失敗しました。
    echo     上記のエラーメッセージを確認してください。
)

:: 自動で閉じたい場合は以下をコメントアウト
pause
exit /b 0


:: ── サブルーチン: 1ファイル変換 ────────────────────────
:convert_file
set "XML_FILE=%~1"
set "XML_DIR=%~dp1"
set "XML_NAME=%~n1"
set "OUT_PDF=%XML_DIR%%XML_NAME%.pdf"

echo 変換中: %~nx1
echo   → %OUT_PDF%

%PY% "%PYTHON_SCRIPT%" "%XML_FILE%" "%OUT_PDF%"

if errorlevel 1 (
    echo   [失敗] ×
    set /a FAIL+=1
) else (
    echo   [成功] ✓
    set /a SUCCESS+=1
)
echo.
goto :eof
