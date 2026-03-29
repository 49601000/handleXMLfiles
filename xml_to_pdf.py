#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
e-Gov 保険料納入告知額・領収済額通知書 XML → PDF 変換ツール
使い方:
  python xml_to_pdf.py <入力XMLファイル> [出力PDFパス]
"""
import xml.etree.ElementTree as ET
import sys, re, subprocess, os

def convert(xml_path, out_path=None):
    if not os.path.exists(xml_path):
        print(f"[エラー] ファイルが見つかりません: {xml_path}")
        return False

    # 出力パス自動生成
    if not out_path:
        base = os.path.splitext(xml_path)[0]
        out_path = base + ".pdf"

    # ── XML パース ──────────────────────────────────────────
    try:
        tree = ET.parse(xml_path)
    except ET.ParseError as e:
        print(f"[エラー] XML解析失敗: {e}")
        return False

    root = tree.getroot()
    d = root.find("hokenRyouRyoshuzumigakutsuchiShoList")
    if d is None:
        print("[エラー] 対応フォーマットではありません（hokenRyouRyoshuzumigakutsuchiShoList が見つかりません）")
        return False

    def g(path, default=""):
        el = d.find(path)
        return el.text.strip() if el is not None and el.text else default

    def wareki(gen, year, mon, day=None):
        s = f"{g(gen)}{g(year)}年{g(mon)}月"
        if day: s += f"{g(day)}日"
        return s

    hakkou       = wareki("hakkouYmdGengou","hakkouYmdYear","hakkouYmdMonth","hakkouYmdDate")
    jigyoshoNum  = g("header/jigyoshoNum")
    jigyoshoKigo = g("header/jigyoshoSeiriKigo")
    jimusho      = g("header/nenkinJimusho1") + "年金事務所"
    mokuteki     = wareki("nouhuMokutekiYearGengou","nouhuMokutekiYear","nouhuMokutekiMonth")
    ryoshu_mok   = wareki("ryoshuNouhuMokutekiYmGengou","ryoshuNouhuMokutekiYmYear","ryoshuNouhuMokutekiYmMonth")
    kigen        = wareki("nouhuKigenGengou","nouhuKigenYear","nouhuKigenMonth","nouhuKigenDate")
    ryoshu_dt    = wareki("ryoshuDtGengo","ryoshuDtYear","ryoshuDtMonth","ryoshuDtDate")
    jigyoshoName = g("jigyoshoNameLine1")
    post         = g("jigyoushoPostCode")
    addr1        = g("jigyoushoShozaichiLine1")
    addr2        = g("jigyoushoShozaichiLine2")

    def fmt(tag): return f"¥{g(tag)}" if g(tag) else "—"

    k_告知 = fmt("kenkouHokenRyou")
    n_告知 = fmt("kouseiNenkinHokenRyou")
    c_告知 = fmt("kodomoKosodateKyoshutsuKin")
    t_告知 = fmt("total")
    k_領収 = fmt("ryoshuKenkouHokenRyou")
    n_領収 = fmt("ryoshuKouseiNenkinHokenRyou")
    c_領収 = fmt("ryoshuKodomoKosodateKyoshutsuKin")
    t_領収 = fmt("ryoshuTotal")

    oshirase_raw  = g("header/oshirase")
    oshirase_html = oshirase_raw.replace("&lt;br/&gt;","<br>").replace("&lt;br /&gt;","<br>")
    oshirase_html = re.sub(
        r'&lt;a href="([^"]+)"&gt;([^&]+)&lt;/a&gt;',
        r'<a href="\1" style="color:#1a4a8a">\2</a>',
        oshirase_html
    )
    oshirase_html = oshirase_html.replace("&lt;","<").replace("&gt;",">")

    # ── HTML 生成 ────────────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<style>
  @page {{ size: A4; margin: 15mm 15mm 12mm 15mm; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Noto Sans CJK JP", "Yu Gothic", "Meiryo", sans-serif;
    font-size: 10pt;
    color: #1a1a1a;
    line-height: 1.5;
  }}
  .doc-title {{
    text-align: center;
    font-size: 16pt;
    font-weight: bold;
    letter-spacing: 0.1em;
    padding: 6pt 0 4pt;
    border-bottom: 2.5pt solid #1a3a6a;
  }}
  .doc-title-sub {{
    text-align: center;
    font-size: 8pt;
    color: #555;
    padding-bottom: 8pt;
    border-bottom: 0.5pt solid #aaa;
    margin-bottom: 8pt;
  }}
  .top-row {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    margin-bottom: 10pt;
  }}
  .addressee .post  {{ font-size: 9pt; color: #444; }}
  .addressee .addr  {{ font-size: 9pt; color: #333; margin-top: 2pt; }}
  .addressee .company {{ font-size: 15pt; font-weight: bold; margin-top: 6pt; letter-spacing: 0.05em; }}
  .addressee .keisho  {{ font-size: 11pt; margin-top: 1pt; }}
  .meta-box {{
    text-align: right;
    font-size: 8.5pt;
    color: #333;
    line-height: 1.9;
    min-width: 180pt;
  }}
  .meta-box .label {{ color: #666; }}
  .main-table {{
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 8pt;
    font-size: 10pt;
  }}
  .main-table th {{
    background: #1a3a6a;
    color: white;
    padding: 6pt 8pt;
    text-align: center;
    font-weight: bold;
    border: 0.5pt solid #1a3a6a;
  }}
  .main-table th .sub {{
    display: block;
    font-size: 7.5pt;
    font-weight: normal;
    color: #b8cfe8;
    margin-top: 1pt;
  }}
  .main-table td {{
    padding: 7pt 10pt;
    border: 0.5pt solid #b0bdd0;
    vertical-align: middle;
  }}
  .main-table tr:nth-child(odd)  td {{ background: #f0f4fa; }}
  .main-table tr:nth-child(even) td {{ background: #ffffff; }}
  .col-label  {{ text-align: center; width: 28%; font-weight: 500; }}
  .col-amount {{
    text-align: right;
    width: 36%;
    font-family: "Courier New", monospace;
    font-size: 11pt;
  }}
  .total-row td {{
    background: #1a3a6a !important;
    color: white;
    font-weight: bold;
    font-size: 12pt;
    padding: 8pt 10pt;
    border-color: #1a3a6a;
  }}
  .kigen-box {{
    background: #fff8e6;
    border: 1pt solid #d4a017;
    border-left: 4pt solid #d4a017;
    border-radius: 3pt;
    padding: 7pt 14pt;
    margin-bottom: 8pt;
    display: flex;
    align-items: center;
    gap: 20pt;
  }}
  .kigen-label {{ font-size: 9pt; font-weight: bold; color: #7a5a00; white-space: nowrap; }}
  .kigen-date  {{ font-size: 14pt; font-weight: bold; color: #8b1a1a; }}
  .ryoshu-info {{ font-size: 8.5pt; color: #666; margin-left: auto; }}
  .section-header {{
    background: #1a3a6a; color: white;
    font-size: 9pt; font-weight: bold;
    padding: 4pt 10pt;
    display: inline-block;
    border-radius: 2pt 2pt 0 0;
  }}
  .oshirase-body {{
    background: #f8f9fc;
    border: 0.5pt solid #b0bdd0;
    border-top: none;
    padding: 8pt 12pt;
    font-size: 8pt;
    color: #333;
    line-height: 1.75;
    margin-bottom: 8pt;
  }}
  .footer {{
    margin-top: 6pt;
    padding-top: 5pt;
    border-top: 0.5pt solid #aaa;
    display: flex;
    justify-content: space-between;
    font-size: 7pt;
    color: #666;
  }}
</style>
</head>
<body>

<div class="doc-title">保険料納入告知額・領収済額通知書</div>
<div class="doc-title-sub">Health Insurance and Welfare Pension Premium Notice &amp; Receipt</div>

<div class="top-row">
  <div class="addressee">
    <div class="post">〒{post}</div>
    <div class="addr">{addr1}　{addr2}</div>
    <div class="company">{jigyoshoName}</div>
    <div class="keisho">　御中</div>
  </div>
  <div class="meta-box">
    <div><span class="label">発行日　</span>{hakkou}</div>
    <div><span class="label">事業所番号　</span>{jigyoshoNum}　{jigyoshoKigo}</div>
    <div><span class="label">管轄年金事務所　</span>{jimusho}</div>
  </div>
</div>

<table class="main-table">
  <thead>
    <tr>
      <th style="width:28%">保険の種類</th>
      <th style="width:36%">保険料納入告知額<span class="sub">（{mokuteki}分）</span></th>
      <th style="width:36%">領収済額<span class="sub">（{ryoshu_mok}分）</span></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="col-label">健康保険料</td>
      <td class="col-amount">{k_告知}</td>
      <td class="col-amount">{k_領収}</td>
    </tr>
    <tr>
      <td class="col-label">厚生年金保険料</td>
      <td class="col-amount">{n_告知}</td>
      <td class="col-amount">{n_領収}</td>
    </tr>
    <tr>
      <td class="col-label">子ども・子育て拠出金</td>
      <td class="col-amount">{c_告知}</td>
      <td class="col-amount">{c_領収}</td>
    </tr>
    <tr class="total-row">
      <td class="col-label">合　　計</td>
      <td class="col-amount">{t_告知}</td>
      <td class="col-amount">{t_領収}</td>
    </tr>
  </tbody>
</table>

<div class="kigen-box">
  <span class="kigen-label">▶ 納付期限</span>
  <span class="kigen-date">{kigen}</span>
  <span class="ryoshu-info">領収日：{ryoshu_dt}</span>
</div>

<div>
  <div class="section-header">お知らせ</div>
  <div class="oshirase-body">{oshirase_html}</div>
</div>

<div class="footer">
  <span>日本年金機構　https://www.nenkin.go.jp/service/kounen/info/oshirase/20140627.html</span>
  <span>全国健康保険協会（協会けんぽ）　https://www.kyoukaikenpo.or.jp/event/cat550/noukoku/</span>
</div>

</body>
</html>
"""

    # 一時HTMLファイル
    html_tmp = out_path.replace(".pdf", "_tmp.html")
    with open(html_tmp, "w", encoding="utf-8") as f:
        f.write(html)

    # wkhtmltopdf で PDF化
    result = subprocess.run([
        "wkhtmltopdf",
        "--encoding", "UTF-8",
        "--page-size", "A4",
        "--margin-top",    "0",
        "--margin-bottom", "0",
        "--margin-left",   "0",
        "--margin-right",  "0",
        "--enable-local-file-access",
        "--quiet",
        html_tmp, out_path
    ], capture_output=True, text=True)

    # 一時ファイル削除
    try: os.remove(html_tmp)
    except: pass

    if result.returncode != 0:
        print(f"[エラー] PDF変換失敗: {result.stderr}")
        return False

    print(f"[完了] {os.path.basename(xml_path)} → {out_path}  ({os.path.getsize(out_path)//1024} KB)")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("使い方: python xml_to_pdf.py <XMLファイル> [出力PDFパス]")
        sys.exit(1)
    xml_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) >= 3 else None
    ok = convert(xml_path, out_path)
    sys.exit(0 if ok else 1)
