#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
e-Gov XML → PDF 変換アプリ（ブラウザUI版・外部ツール不要）
BATから起動 → http://localhost:5963 が自動で開く
依存: reportlab (pip install reportlab) のみ
"""
import os, re, sys, json, base64, tempfile, threading, webbrowser
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse
import subprocess
# ── reportlab インポート ──────────────────────────────────
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        HRFlowable, KeepTogether
    )
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_OK = True
except ImportError:
    REPORTLAB_OK = False
# ── 日本語フォント登録 ────────────────────────────────────
FONT_NAME = "HeiseiMin-W3"   # reportlab 同梱CIDフォント（日本語対応）
FONT_BOLD = "HeiseiMin-W3"
def register_japanese_fonts():
    """reportlab 同梱の CID フォントを使用（追加ファイル不要）"""
    global FONT_NAME, FONT_BOLD
    try:
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiMin-W3"))
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
        FONT_NAME = "HeiseiMin-W3"
        FONT_BOLD = "HeiseiKakuGo-W5"
        return True
    except Exception:
        pass
    # Windows: Meiryo / Yu Gothic を探す
    candidates = [
        (r"C:\Windows\Fonts\meiryo.ttc",   "Meiryo",   0),
        (r"C:\Windows\Fonts\YuGothM.ttc",  "YuGothic", 0),
        (r"C:\Windows\Fonts\msgothic.ttc", "MSGothic", 0),
    ]
    for path, name, idx in candidates:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=idx))
                FONT_NAME = name
                FONT_BOLD = name
                return True
            except Exception:
                continue
    return False
if REPORTLAB_OK:
    register_japanese_fonts()
# ── XML データ抽出 ────────────────────────────────────────
def parse_xml(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    d = root.find("hokenRyouRyoshuzumigakutsuchiShoList")
    if d is None:
        raise ValueError("対応フォーマットではありません")
    def g(path, default=""):
        el = d.find(path)
        return el.text.strip() if el is not None and el.text else default
    def wareki(gen, year, mon, day=None):
        s = f"{g(gen)}{g(year)}年{g(mon)}月"
        if day:
            s += f"{g(day)}日"
        return s
    def fmt(tag):
        v = g(tag)
        return f"¥{v}" if v else "—"
    oshirase = g("header/oshirase")
    oshirase = re.sub(r'<br\s*/?>', '\n', oshirase)
    oshirase = re.sub(r'<[^>]+>', '', oshirase)
    oshirase = oshirase.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return {
        "hakkou":       wareki("hakkouYmdGengou", "hakkouYmdYear", "hakkouYmdMonth", "hakkouYmdDate"),
        "jigyoshoNum":  g("header/jigyoshoNum"),
        "jigyoshoKigo": g("header/jigyoshoSeiriKigo"),
        "jimusho":      g("header/nenkinJimusho1") + "年金事務所",
        "mokuteki":     wareki("nouhuMokutekiYmGengou", "nouhuMokutekiYmYear", "nouhuMokutekiYmMonth"),
        "ryoshu_mok":   wareki("ryoshuNouhuMokutekiYmGengou", "ryoshuNouhuMokutekiYmYear", "ryoshuNouhuMokutekiYmMonth"),
        "kigen":        wareki("nouhuKigenGengou", "nouhuKigenYear", "nouhuKigenMonth", "nouhuKigenDate"),
        "ryoshu_dt":    wareki("ryoshuDtGengo", "ryoshuDtYear", "ryoshuDtMonth", "ryoshuDtDate"),
        "jigyoshoName": g("jigyoshoNameLine1"),
        "post":         g("jigyoushoPostCode"),
        "addr1":        g("jigyoushoShozaichiLine1"),
        "addr2":        g("jigyoushoShozaichiLine2"),
        "k_告知": fmt("kenkouHokenRyou"),
        "n_告知": fmt("kouseiNenkinHokenRyou"),
        "c_告知": fmt("kodomoKosodateKyoshutsuKin"),
        "t_告知": fmt("total"),
        "k_領収": fmt("ryoshuKenkouHokenRyou"),
        "n_領収": fmt("ryoshuKouseiNenkinHokenRyou"),
        "c_領収": fmt("ryoshuKodomoKosodateKyoshutsuKin"),
        "t_領収": fmt("ryoshuTotal"),
        "oshirase": oshirase,
    }
# ── PDF 生成 ──────────────────────────────────────────────
NAVY  = colors.HexColor("#1a3a6a")
LIGHT = colors.HexColor("#f0f4fa")
GOLD  = colors.HexColor("#d4a017")
CREAM = colors.HexColor("#fff8e6")
DARK_RED = colors.HexColor("#8b1a1a")
GRAY  = colors.HexColor("#64748b")
BORDER= colors.HexColor("#b0bdd0")
WHITE = colors.white
def make_pdf(data: dict, out_path: str):
    doc = SimpleDocTemplate(
        out_path,
        pagesize=A4,
        leftMargin=15*mm, rightMargin=15*mm,
        topMargin=12*mm, bottomMargin=12*mm,
    )
    W = A4[0] - 30*mm  # 有効幅
    fn  = FONT_NAME
    fnb = FONT_BOLD
    def ps(size, bold=False, align=TA_LEFT, color=colors.black, leading=None):
        return ParagraphStyle(
            "x",
            fontName=fnb if bold else fn,
            fontSize=size,
            textColor=color,
            alignment=align,
            leading=leading or size * 1.4,
            wordWrap='CJK',
        )
    story = []
    # ── タイトル ──
    story.append(Paragraph("保険料納入告知額・領収済額通知書",
                            ps(16, bold=True, align=TA_CENTER, color=NAVY)))
    story.append(HRFlowable(width="100%", thickness=2, color=NAVY, spaceAfter=2))
    story.append(Paragraph(
        "Health Insurance and Welfare Pension Premium Notice &amp; Receipt",
        ps(8, align=TA_CENTER, color=GRAY)))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=6))
    # ── 宛先 ＋ 発行情報（2列） ──
    addr_lines = [
        Paragraph(f"〒{data['post']}", ps(9, color=colors.HexColor("#444444"))),
        Paragraph(f"{data['addr1']}　{data['addr2']}", ps(9, color=colors.HexColor("#333333"))),
        Spacer(1, 3),
        Paragraph(data["jigyoshoName"], ps(14, bold=True)),
        Paragraph("　御中", ps(11)),
    ]
    meta_lines = [
        Paragraph(f"<font color='#666666'>発行日　</font>{data['hakkou']}", ps(8.5, align=TA_RIGHT)),
        Paragraph(f"<font color='#666666'>事業所番号　</font>{data['jigyoshoNum']}　{data['jigyoshoKigo']}", ps(8.5, align=TA_RIGHT)),
        Paragraph(f"<font color='#666666'>管轄年金事務所　</font>{data['jimusho']}", ps(8.5, align=TA_RIGHT)),
    ]
    top_table = Table(
        [[addr_lines, meta_lines]],
        colWidths=[W * 0.55, W * 0.45],
    )
    top_table.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING",  (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
        ("BOTTOMPADDING",(0,0), (-1,-1), 0),
        ("TOPPADDING",   (0,0), (-1,-1), 0),
    ]))
    story.append(top_table)
    story.append(Spacer(1, 8*mm))
    # ── 保険料テーブル ──
    col_w = [W * 0.28, W * 0.36, W * 0.36]
    th_ps = ps(9, bold=True, align=TA_CENTER, color=WHITE)
    td_ps_c = ps(9, align=TA_CENTER)
    td_ps_r = ps(10, align=TA_RIGHT)
    header_row = [
        Paragraph("保険の種類", th_ps),
        Paragraph(f"保険料納入告知額\n（{data['mokuteki']}分）", th_ps),
        Paragraph(f"領収済額\n（{data['ryoshu_mok']}分）", th_ps),
    ]
    rows = [
        ["健康保険料",       data["k_告知"], data["k_領収"]],
        ["厚生年金保険料",   data["n_告知"], data["n_領収"]],
        ["子ども・子育て\n拠出金", data["c_告知"], data["c_領収"]],
        ["合　　計",         data["t_告知"], data["t_領収"]],
    ]
    table_data = [header_row] + [
        [Paragraph(r[0], td_ps_c),
         Paragraph(r[1], td_ps_r),
         Paragraph(r[2], td_ps_r)]
        for r in rows
    ]
    ins_table = Table(table_data, colWidths=col_w, repeatRows=1)
    ins_table.setStyle(TableStyle([
        # ヘッダ背景
        ("BACKGROUND",    (0,0), (-1,0), NAVY),
        ("TEXTCOLOR",     (0,0), (-1,0), WHITE),
        # 奇数行
        ("BACKGROUND",    (0,1), (-1,1), LIGHT),
        ("BACKGROUND",    (0,3), (-1,3), LIGHT),
        # 合計行
        ("BACKGROUND",    (0,4), (-1,4), NAVY),
        ("TEXTCOLOR",     (0,4), (-1,4), WHITE),
        # 罫線
        ("GRID",          (0,0), (-1,-1), 0.5, BORDER),
        ("LINEABOVE",     (0,0), (-1,0), 0.5, NAVY),
        # パディング
        ("TOPPADDING",    (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING",   (0,0), (-1,-1), 8),
        ("RIGHTPADDING",  (0,0), (-1,-1), 8),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("FONTNAME",      (0,4), (-1,4), fnb),
        ("FONTSIZE",      (0,4), (-1,4), 11),
    ]))
    story.append(ins_table)
    story.append(Spacer(1, 4*mm))
    # ── 納付期限ボックス ──
    kigen_data = [[
        Paragraph("▶ 納付期限", ps(9, bold=True, color=colors.HexColor("#7a5a00"))),
        Paragraph(data["kigen"], ps(14, bold=True, color=DARK_RED)),
        Paragraph(f"領収日：{data['ryoshu_dt']}", ps(8.5, align=TA_RIGHT, color=GRAY)),
    ]]
    kigen_table = Table(kigen_data, colWidths=[W*0.25, W*0.40, W*0.35])
    kigen_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), CREAM),
        ("LINEABOVE",     (0,0), (-1,0), 1, GOLD),
        ("LINEBELOW",     (0,0), (-1,0), 1, GOLD),
        ("LINEBEFORE",    (0,0), (0,-1), 4, GOLD),
        ("LINEAFTER",     (-1,0),(-1,-1),1, GOLD),
        ("VALIGN",        (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING",    (0,0), (-1,-1), 7),
        ("BOTTOMPADDING", (0,0), (-1,-1), 7),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
        ("RIGHTPADDING",  (0,0), (-1,-1), 10),
    ]))
    story.append(kigen_table)
    story.append(Spacer(1, 4*mm))
    # ── お知らせ ──
    label_data = [[Paragraph("お知らせ", ps(9, bold=True, color=WHITE))]]
    label_table = Table(label_data, colWidths=[W * 0.25])
    label_table.setStyle(TableStyle([
        ("BACKGROUND",    (0,0), (-1,-1), NAVY),
        ("TOPPADDING",    (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING",   (0,0), (-1,-1), 10),
    ]))
    story.append(label_table)
    oshirase_text = data["oshirase"].replace("\n", "<br/>")
    oshirase_pstyle = ParagraphStyle(
        "oshirase",
        fontName=fn, fontSize=8, leading=13,
        textColor=colors.HexColor("#333333"),
        leftPadding=10, rightPadding=10,
        topPadding=8, bottomPadding=8,
        wordWrap='CJK',
        backColor=colors.HexColor("#f8f9fc"),
        borderColor=BORDER, borderWidth=0.5, borderPadding=0,
    )
    story.append(Paragraph(oshirase_text, oshirase_pstyle))
    story.append(Spacer(1, 4*mm))
    # ── フッター ──
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceBefore=2, spaceAfter=3))
    footer_data = [[
        Paragraph("日本年金機構　https://www.nenkin.go.jp/", ps(7, color=GRAY)),
        Paragraph("全国健康保険協会（協会けんぽ）　https://www.kyoukaikenpo.or.jp/", ps(7, align=TA_RIGHT, color=GRAY)),
    ]]
    footer_table = Table(footer_data, colWidths=[W*0.5, W*0.5])
    footer_table.setStyle(TableStyle([
        ("LEFTPADDING",  (0,0), (-1,-1), 0),
        ("RIGHTPADDING", (0,0), (-1,-1), 0),
        ("TOPPADDING",   (0,0), (-1,-1), 0),
        ("BOTTOMPADDING",(0,0), (-1,-1), 0),
    ]))
    story.append(footer_table)
    doc.build(story)
# ── UI HTML ─────────────────────────────────────────────
UI_HTML = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<title>e-Gov XML → PDF 変換ツール</title>
<style>
  :root {
    --bg:     #f4f6fb;
    --card:   #ffffff;
    --navy:   #1a3a6a;
    --blue:   #2563eb;
    --green:  #16a34a;
    --red:    #dc2626;
    --border: #dde3ef;
    --text:   #1e293b;
    --muted:  #64748b;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: "Yu Gothic UI", "Meiryo UI", "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 32px 16px;
  }
  header { width:100%; max-width:680px; margin-bottom:24px; text-align:center; }
  header h1 {
    font-size:22px; font-weight:700; color:var(--navy);
    letter-spacing:.04em; display:flex; align-items:center;
    justify-content:center; gap:10px;
  }
  header h1 svg { width:28px; height:28px; }
  header p { font-size:13px; color:var(--muted); margin-top:6px; }
  .card {
    background:var(--card); border:1px solid var(--border);
    border-radius:12px; padding:28px 32px;
    width:100%; max-width:680px; margin-bottom:16px;
    box-shadow:0 2px 8px rgba(0,0,0,.06);
  }
  .card-title {
    font-size:13px; font-weight:600; color:var(--muted);
    text-transform:uppercase; letter-spacing:.08em;
    margin-bottom:16px; display:flex; align-items:center; gap:8px;
  }
  .card-title::before {
    content:""; width:3px; height:14px;
    background:var(--navy); border-radius:2px; display:inline-block;
  }
  #drop-zone {
    border:2px dashed var(--border); border-radius:10px;
    padding:36px 20px; text-align:center; cursor:pointer;
    transition:all .2s; background:#f8faff;
  }
  #drop-zone:hover, #drop-zone.drag-over { border-color:var(--blue); background:#eff6ff; }
  #drop-zone svg { width:44px; height:44px; color:#93afd4; margin-bottom:10px; }
  #drop-zone p   { font-size:14px; color:var(--muted); }
  #drop-zone strong { color:var(--blue); }
  #file-input { display:none; }
  #file-list { margin-top:16px; display:flex; flex-direction:column; gap:8px; }
  .file-item {
    display:flex; align-items:center; gap:10px;
    padding:10px 14px; background:#f8faff;
    border:1px solid var(--border); border-radius:8px;
    font-size:13px; transition:border-color .15s;
  }
  .file-item svg { width:18px; height:18px; color:var(--navy); flex-shrink:0; }
  .file-item .fname { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .file-item .fsize { font-size:11px; color:var(--muted); white-space:nowrap; }
  .file-item .remove-btn {
    background:none; border:none; cursor:pointer; color:#aaa;
    font-size:16px; padding:2px 4px; line-height:1;
    border-radius:4px; transition:color .15s;
  }
  .file-item .remove-btn:hover { color:var(--red); }
  .output-row { display:flex; gap:8px; align-items:center; }
  .output-row input {
    flex:1; padding:9px 12px; border:1px solid var(--border);
    border-radius:8px; font-size:13px; font-family:"Consolas",monospace;
    background:#f8faff; outline:none; transition:border-color .2s;
  }
  .output-row input:focus { border-color:var(--blue); }
  #convert-btn {
    width:100%; padding:14px; background:var(--navy);
    color:white; border:none; border-radius:10px;
    font-size:15px; font-weight:600; cursor:pointer;
    letter-spacing:.04em; display:flex; align-items:center;
    justify-content:center; gap:10px; transition:background .15s, transform .1s;
  }
  #convert-btn:hover:not(:disabled) { background:#162e55; }
  #convert-btn:active:not(:disabled) { transform:scale(.98); }
  #convert-btn:disabled { background:#94a3b8; cursor:not-allowed; }
  #convert-btn svg { width:20px; height:20px; }
  #log-area {
    background:#0f172a; color:#94f0d4; border-radius:8px;
    padding:14px 16px; font-family:"Consolas","Courier New",monospace;
    font-size:12px; line-height:1.7; min-height:80px; max-height:220px;
    overflow-y:auto; white-space:pre-wrap; word-break:break-all;
  }
  .log-ok  { color:#4ade80; }
  .log-err { color:#f87171; }
  .log-inf { color:#60a5fa; }
  #result-bar {
    display:none; align-items:center; justify-content:space-between;
    gap:12px; padding:12px 20px; border-radius:10px;
    font-size:13px; font-weight:600; margin-top:12px;
  }
  #result-bar.success { background:#f0fdf4; border:1px solid #86efac; color:var(--green); }
  #result-bar.error   { background:#fef2f2; border:1px solid #fca5a5; color:var(--red); }
  #open-folder-btn {
    padding:6px 14px; background:var(--green); color:white;
    border:none; border-radius:6px; cursor:pointer;
    font-size:12px; font-weight:600; transition:background .15s;
  }
  #open-folder-btn:hover { background:#15803d; }
  .warn-box {
    background:#fffbeb; border:1px solid #fcd34d;
    border-left:4px solid #f59e0b; border-radius:8px;
    padding:12px 16px; font-size:12px; color:#78350f;
    display:flex; gap:10px; align-items:flex-start;
  }
  .warn-box svg { width:18px; height:18px; flex-shrink:0; margin-top:1px; color:#f59e0b; }
  @keyframes spin { to { transform:rotate(360deg); } }
  .spin { animation:spin .8s linear infinite; display:inline-block; }
</style>
</head>
<body>
<header>
  <h1>
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <line x1="16" y1="13" x2="8" y2="13"/>
      <line x1="16" y1="17" x2="8" y2="17"/>
    </svg>
    e-Gov XML → PDF 変換ツール
  </h1>
  <p>e-Govで取得した行政XMLを印刷可能なPDFに変換します</p>
</header>
<!-- reportlab チェック -->
<div id="rl-warn" class="card" style="display:none;padding:20px 24px;">
  <div class="warn-box">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>
      <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
    </svg>
    <div>
      <strong>reportlab が見つかりません</strong><br>
      コマンドプロンプトで以下を実行してください：<br>
      <code style="background:#fef3c7;padding:2px 6px;border-radius:3px;">pip install reportlab</code>
    </div>
  </div>
</div>
<!-- ① XMLファイル選択 -->
<div class="card">
  <div class="card-title">① XMLファイルを選択</div>
  <div id="drop-zone" onclick="document.getElementById('file-input').click()">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
      <polyline points="17 8 12 3 7 8"/>
      <line x1="12" y1="3" x2="12" y2="15"/>
    </svg>
    <p><strong>クリックしてXMLを選択</strong>　またはここにドロップ</p>
    <p style="font-size:11px;margin-top:4px;color:#94a3b8">複数ファイル同時対応</p>
  </div>
  <input type="file" id="file-input" accept=".xml" multiple>
  <div id="file-list"></div>
</div>
<!-- ② 出力先フォルダ -->
<div class="card">
  <div class="card-title">② 出力先フォルダ</div>
  <div class="output-row">
    <input type="text" id="out-dir" placeholder="空欄 = BATファイルと同じフォルダに保存">
  </div>
  <p style="font-size:11px;color:var(--muted);margin-top:8px">
    ※ 空欄のままにすると、BATファイルと同じフォルダにPDFを保存します
  </p>
</div>
<!-- ③ 変換実行 -->
<div class="card">
  <button id="convert-btn" onclick="startConvert()" disabled>
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <polyline points="1 4 1 10 7 10"/>
      <path d="M3.51 15a9 9 0 1 0 .49-4.58"/>
    </svg>
    PDF に変換する
  </button>
  <div id="result-bar">
    <span id="result-msg"></span>
    <button id="open-folder-btn" onclick="openFolder()" style="display:none">フォルダを開く</button>
  </div>
  <div style="margin-top:16px">
    <div class="card-title" style="margin-bottom:8px">変換ログ</div>
    <div id="log-area">変換を開始するとここにログが表示されます...</div>
  </div>
</div>
<script>
const fileInput  = document.getElementById('file-input');
const dropZone   = document.getElementById('drop-zone');
const fileList   = document.getElementById('file-list');
const convertBtn = document.getElementById('convert-btn');
const logArea    = document.getElementById('log-area');
const resultBar  = document.getElementById('result-bar');
const resultMsg  = document.getElementById('result-msg');
let files = [];
let lastOutDir = "";
fetch('/api/check').then(r=>r.json()).then(d=>{
  if (!d.reportlab) document.getElementById('rl-warn').style.display='block';
});
fileInput.addEventListener('change', e => addFiles([...e.target.files]));
dropZone.addEventListener('dragover',  e=>{ e.preventDefault(); dropZone.classList.add('drag-over'); });
dropZone.addEventListener('dragleave', ()=> dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', e=>{
  e.preventDefault(); dropZone.classList.remove('drag-over');
  addFiles([...e.dataTransfer.files]);
});
function addFiles(newFiles) {
  newFiles.forEach(f => {
    if (!f.name.endsWith('.xml')) return;
    if (files.find(x => x.name === f.name)) return;
    files.push({ file: f, name: f.name, size: f.size });
  });
  renderFileList();
}
function removeFile(i) { files.splice(i, 1); renderFileList(); }
function renderFileList() {
  fileList.innerHTML = '';
  convertBtn.disabled = files.length === 0;
  files.forEach((f, i) => {
    const el = document.createElement('div');
    el.className = 'file-item'; el.id = `file-${i}`;
    el.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 2 14 8 20 8"/>
      </svg>
      <span class="fname">${f.name}</span>
      <span class="fsize">${(f.size/1024).toFixed(1)} KB</span>
      <button class="remove-btn" onclick="removeFile(${i})">×</button>`;
    fileList.appendChild(el);
  });
}
async function startConvert() {
  if (files.length === 0) return;
  convertBtn.disabled = true;
  convertBtn.innerHTML = '<span class="spin">↻</span> 変換中...';
  resultBar.style.display = 'none';
  logArea.innerHTML = '';
  const outDir = document.getElementById('out-dir').value.trim();
  let ok = 0, ng = 0;
  for (let i = 0; i < files.length; i++) {
    const f = files[i];
    log(`[${i+1}/${files.length}] ${f.name} を変換中...`, 'inf');
    const b64 = await toBase64(f.file);
    try {
      const res = await fetch('/api/convert', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ filename: f.name, data: b64, out_dir: outDir })
      });
      const d = await res.json();
      if (d.ok) {
        log(`  ✓ 完了 → ${d.out_path}`, 'ok');
        lastOutDir = d.out_dir; ok++;
        const item = document.getElementById(`file-${i}`);
        if (item) item.style.borderColor = '#86efac';
      } else {
        log(`  ✗ 失敗: ${d.error}`, 'err'); ng++;
      }
    } catch(e) {
      log(`  ✗ 通信エラー: ${e}`, 'err'); ng++;
    }
  }
  convertBtn.disabled = false;
  convertBtn.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4.58"/></svg> PDF に変換する`;
  resultBar.style.display = 'flex';
  if (ng === 0) {
    resultBar.className = 'success';
    resultMsg.textContent = `✓ ${ok}件すべて変換完了`;
    document.getElementById('open-folder-btn').style.display = 'inline-block';
  } else {
    resultBar.className = 'error';
    resultMsg.textContent = `✓ ${ok}件成功 ／ ✗ ${ng}件失敗`;
    document.getElementById('open-folder-btn').style.display = ok > 0 ? 'inline-block' : 'none';
  }
}
function openFolder() {
  fetch('/api/open_folder', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ path: lastOutDir })
  });
}
function toBase64(file) {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(r.result.split(',')[1]);
    r.onerror = rej;
    r.readAsDataURL(file);
  });
}
function log(msg, type='') {
  const span = document.createElement('span');
  span.className = type ? `log-${type}` : '';
  span.textContent = msg + '\n';
  logArea.appendChild(span);
  logArea.scrollTop = logArea.scrollHeight;
}
</script>
</body>
</html>
"""
# ── HTTPリクエストハンドラ ────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass
    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def send_html(self, html: str):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self.send_html(UI_HTML)
        elif path == "/api/check":
            self.send_json({"reportlab": REPORTLAB_OK})
        else:
            self.send_response(404)
            self.end_headers()
    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/convert":
            self._handle_convert()
        elif path == "/api/open_folder":
            self._handle_open_folder()
        else:
            self.send_response(404)
            self.end_headers()
    def _handle_convert(self):
        if not REPORTLAB_OK:
            self.send_json({"ok": False, "error": "reportlab がインストールされていません。pip install reportlab を実行してください。"})
            return
        try:
            data     = self.read_json_body()
            filename = data["filename"]
            raw      = base64.b64decode(data["data"])
            out_dir  = data.get("out_dir", "").strip()
            with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
                tmp.write(raw)
                tmp_xml = tmp.name
            try:
                xml_data = parse_xml(tmp_xml)
            except Exception as e:
                os.remove(tmp_xml)
                self.send_json({"ok": False, "error": str(e)})
                return
            finally:
                try: os.remove(tmp_xml)
                except: pass
            base_name = os.path.splitext(filename)[0] + ".pdf"
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
                out_path     = os.path.join(out_dir, base_name)
                resolved_dir = out_dir
            else:
                # BATファイル（スクリプト）と同じフォルダをデフォルトにする
                script_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
                out_path     = os.path.join(script_dir, base_name)
                resolved_dir = script_dir
            make_pdf(xml_data, out_path)
            self.send_json({"ok": True, "out_path": out_path, "out_dir": resolved_dir})
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)})
    def _handle_open_folder(self):
        try:
            data = self.read_json_body()
            path = data.get("path", "")
            if os.path.isdir(path):
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", path])
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", path])
                else:
                    subprocess.Popen(["xdg-open", path])
            self.send_json({"ok": True})
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)})
# ── 起動 ──────────────────────────────────────────────────
PORT = 5963
def open_browser():
    import time; time.sleep(0.8)
    webbrowser.open(f"http://localhost:{PORT}")
if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"  e-Gov XML → PDF 変換ツール")
    print(f"  http://localhost:{PORT} で起動中...")
    print(f"  reportlab: {'OK' if REPORTLAB_OK else '未インストール (pip install reportlab)'}")
    print(f"  終了するにはこのウィンドウを閉じてください")
    threading.Thread(target=open_browser, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()