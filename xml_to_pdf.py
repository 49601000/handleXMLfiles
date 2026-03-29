#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
e-Gov 保険料納入告知額・領収済額通知書 XML → PDF 変換ツール
使い方:
  python xml_to_pdf.py <入力XMLファイル> [出力PDFパス]

依存: reportlab のみ（pip install reportlab）
"""
import os, sys

# ── xml_pdf_app.py と同じフォルダにあるので import ──────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

try:
    from xml_pdf_app import parse_xml, make_pdf, REPORTLAB_OK, register_japanese_fonts
except ImportError as e:
    print(f"[エラー] xml_pdf_app.py が見つかりません: {e}")
    print(f"  確認先: {SCRIPT_DIR}")
    sys.exit(1)

if not REPORTLAB_OK:
    print("[エラー] reportlab がインストールされていません。")
    print("  以下を実行してください: pip install reportlab")
    sys.exit(1)

# フォント登録（import時に実行済みだが念のため）
register_japanese_fonts()


import traceback
import glob

def process_file(xml_path: str, out_path: str = None) -> bool:
    """1つのXMLファイルをPDFに変換する。成功時True、失敗時Falseを返す。"""
    if not os.path.isfile(xml_path):
        print(f"[エラー] 読み込めるファイルではありません: {xml_path}")
        return False

    # 出力パス自動生成
    if not out_path:
        base = os.path.splitext(xml_path)[0]
        out_path = base + ".pdf"

    # 出力先ディレクトリの確保
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # XML パース
    try:
        data = parse_xml(xml_path)
    except Exception as e:
        print(f"[エラー] {os.path.basename(xml_path)} のXML解析失敗: {e}")
        return False

    # PDF 生成
    try:
        make_pdf(data, out_path)
    except Exception as e:
        print(f"[エラー] {os.path.basename(xml_path)} のPDF生成に失敗しました: {e}")
        traceback.print_exc()
        return False

    size_kb = os.path.getsize(out_path) // 1024
    print(f"[完了] {os.path.basename(xml_path)} → {out_path}  ({size_kb} KB)")
    return True

def process_target(target_path: str, out_path: str = None) -> bool:
    """指定されたパス（ファイルまたはディレクトリ）を処理する"""
    if os.path.isdir(target_path):
        success = True
        xml_files = glob.glob(os.path.join(target_path, "*.xml"))
        if not xml_files:
            print(f"[警告] ディレクトリ内にXMLファイルが見つかりません: {target_path}")
            return False

        print(f"[処理開始] ディレクトリ内の {len(xml_files)} 件のXMLファイルを処理します...")
        for xml_file in xml_files:
            # バッチファイル等からディレクトリ名+'.pdf'が渡されるかもしれないので、
            # ディレクトリ処理時は単独ファイル用のout_pathを無視して自動生成させる
            if out_path and out_path.lower().endswith(".pdf"):
                file_out = None
            elif out_path:
                os.makedirs(out_path, exist_ok=True)
                file_out = os.path.join(out_path, os.path.basename(xml_file).replace('.xml', '.pdf'))
            else:
                file_out = None
                
            if not process_file(xml_file, file_out):
                success = False
        return success
    else:
        return process_file(target_path, out_path)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python xml_to_pdf.py <XMLファイルまたはディレクトリ> [出力PDFパス]")
        sys.exit(1)

    target_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) >= 3 else None
    ok = process_target(target_path, out_path)
    sys.exit(0 if ok else 1)
