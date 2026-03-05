#!/usr/bin/env python3
"""
広告監査ツール — ローカルWebサーバー
Google Search Console の ZIPまたはCSVをアップロードして監査レポートを自動生成する

起動方法:
  python3 scripts/web_app.py
  → http://localhost:5000 をブラウザで開く
"""

import csv
import io
import json
import sys
import uuid
from urllib.parse import quote
import zipfile
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

from flask import Flask, request, redirect, url_for, send_file, abort, Response

# scripts/ ディレクトリを sys.path に追加
sys.path.insert(0, str(Path(__file__).parent))
from analyze_search_console import (
    parse_csvs, normalize_query_data, normalize_page_data,
    normalize_device_data, normalize_country_data,
    detect_industry, detect_location, detect_site, detect_period,
    run_all_checks, calculate_score, build_benchmarks,
)
from generate_report import generate_reports, get_grade, make_bar, count_by_severity

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB 上限

BASE_DIR    = Path(__file__).parent.parent
# Vercel のサーバーレス環境では /tmp のみ書き込み可能
import os as _os
REPORTS_DIR = Path("/tmp/reports") if _os.environ.get("VERCEL") else BASE_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ===== ページ共通ヘッダー / フッター =====

def _page(title, body):
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} — Ads Audit JP</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;background:#f0f4f8;color:#1e293b;min-height:100vh}}
header{{background:#1e293b;color:#fff;padding:1rem 2rem;display:flex;align-items:center;gap:1rem}}
header h1{{font-size:1.2rem;font-weight:700}}
header span{{font-size:.8rem;color:#94a3b8}}
header nav{{margin-left:auto;display:flex;gap:1rem}}
header nav a{{color:#94a3b8;text-decoration:none;font-size:.9rem;padding:.3rem .75rem;border-radius:6px}}
header nav a:hover{{background:#334155;color:#fff}}
.container{{max-width:900px;margin:2rem auto;padding:0 1rem}}
.card{{background:#fff;border-radius:16px;box-shadow:0 2px 8px rgba(0,0,0,.08);padding:2rem;margin-bottom:1.5rem}}
.btn{{display:inline-block;padding:.75rem 2rem;border-radius:8px;font-weight:700;cursor:pointer;text-decoration:none;border:none;font-size:1rem}}
.btn-primary{{background:#6366f1;color:#fff}}
.btn-primary:hover{{background:#4f46e5}}
.btn-secondary{{background:#e2e8f0;color:#1e293b}}
.btn-secondary:hover{{background:#cbd5e1}}
.btn-green{{background:#22c55e;color:#fff}}
.btn-green:hover{{background:#16a34a}}
footer{{text-align:center;padding:2rem;color:#94a3b8;font-size:.8rem}}
</style>
</head>
<body>
<header>
  <h1>Ads Audit JP</h1>
  <span>広告監査・最適化ツール</span>
  <nav>
    <a href="/">新規分析</a>
    <a href="/history">履歴一覧</a>
  </nav>
</header>
<div class="container">{body}</div>
<footer>Ads Audit JP — Google Search Console 分析ツール</footer>
</body>
</html>"""


# ===== トップページ（アップロードフォーム）=====

@app.route("/")
def index():
    body = """
<div class="card">
  <h2 style="margin-bottom:1.5rem;font-size:1.4rem">📊 Search Console データをアップロード</h2>

  <form action="/analyze" method="post" enctype="multipart/form-data">

    <!-- ドロップゾーン -->
    <div id="dropzone" style="
      border:2px dashed #6366f1;border-radius:12px;padding:2.5rem;text-align:center;
      background:#f5f3ff;cursor:pointer;margin-bottom:1.5rem;transition:.2s"
      onclick="document.getElementById('file-input').click()"
      ondragover="event.preventDefault();this.style.background='#ede9fe'"
      ondragleave="this.style.background='#f5f3ff'"
      ondrop="handleDrop(event)">
      <div style="font-size:3rem;margin-bottom:.5rem">📂</div>
      <div style="font-weight:700;margin-bottom:.25rem">ZIPファイルをここにドロップ</div>
      <div style="color:#64748b;font-size:.9rem">または クリックして選択</div>
      <div style="color:#94a3b8;font-size:.8rem;margin-top:.5rem">
        .zip（Search Console エクスポート）または .csv（複数選択可）
      </div>
      <div id="selected-file" style="margin-top:.75rem;color:#6366f1;font-weight:600;display:none"></div>
    </div>

    <input type="file" id="file-input" name="files" accept=".zip,.csv"
      multiple style="display:none"
      onchange="showSelected(this)">

    <!-- クライアント名 -->
    <div style="margin-bottom:1.5rem">
      <label style="display:block;font-weight:600;margin-bottom:.4rem">
        クライアント名（任意）
      </label>
      <input type="text" name="client"
        placeholder="例：ポラリス 放課後等デイサービス"
        style="width:100%;padding:.75rem 1rem;border:1px solid #e2e8f0;border-radius:8px;font-size:1rem">
    </div>

    <!-- 送信 -->
    <button type="submit" class="btn btn-primary" style="width:100%;font-size:1.1rem;padding:1rem">
      分析を開始する →
    </button>
  </form>
</div>

<!-- 使い方 -->
<div class="card" style="font-size:.9rem;color:#64748b">
  <h3 style="margin-bottom:.75rem;color:#1e293b">使い方</h3>
  <ol style="padding-left:1.25rem;line-height:2">
    <li>Google Search Console を開き、「検索パフォーマンス」→「エクスポート」→「CSV をダウンロード」</li>
    <li>ダウンロードした ZIP ファイルをそのままアップロード</li>
    <li>「分析を開始する」をクリック — 数秒で監査レポートが生成されます</li>
  </ol>
</div>

<script>
function showSelected(input) {
  const el = document.getElementById('selected-file');
  if (input.files.length > 0) {
    const names = Array.from(input.files).map(f => f.name).join(', ');
    el.textContent = '✅ ' + names;
    el.style.display = 'block';
  }
}
function handleDrop(event) {
  event.preventDefault();
  const input = document.getElementById('file-input');
  const dt = new DataTransfer();
  Array.from(event.dataTransfer.files).forEach(f => dt.items.add(f));
  input.files = dt.files;
  document.getElementById('dropzone').style.background = '#f5f3ff';
  showSelected(input);
}
</script>
"""
    return _page("アップロード", body)


# ===== 分析処理 =====

@app.route("/analyze", methods=["POST"])
def analyze():
    files    = request.files.getlist("files")
    client   = request.form.get("client", "").strip()

    if not files or all(f.filename == "" for f in files):
        return _page("エラー", '<div class="card"><p>ファイルが選択されていません。<a href="/">戻る</a></p></div>'), 400

    result_id  = str(uuid.uuid4())[:8]
    output_dir = REPORTS_DIR / result_id
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_dir = None  # CSVが入るディレクトリ

    try:
        # ===== ZIPまたはCSVを一時ディレクトリに展開 =====
        tmpdir = tempfile.mkdtemp()

        for f in files:
            fname = f.filename or ""
            if fname.lower().endswith(".zip"):
                zip_path = Path(tmpdir) / "upload.zip"
                f.save(str(zip_path))
                with zipfile.ZipFile(zip_path) as zf:
                    zf.extractall(tmpdir)
                zip_path.unlink()
            elif fname.lower().endswith(".csv"):
                import unicodedata
                safe = unicodedata.normalize("NFC", Path(fname).name)
                f.save(str(Path(tmpdir) / safe))

        csv_dir = Path(tmpdir)

        # ===== CSV パース =====
        raw_data     = parse_csvs(csv_dir)
        query_data   = normalize_query_data(raw_data["query"])
        page_data    = normalize_page_data(raw_data["page"])
        device_data  = normalize_device_data(raw_data["device"])
        country_data = normalize_country_data(raw_data["country"])
        date_data    = raw_data["date"]

        if not query_data and not page_data:
            shutil.rmtree(tmpdir, ignore_errors=True)
            return _page("エラー", """
<div class="card">
  <h2 style="color:#ef4444;margin-bottom:1rem">CSVが読み取れませんでした</h2>
  <p>「クエリ.csv」または「ページ.csv」が含まれるZIPファイルをアップロードしてください。</p>
  <p style="margin-top:1rem"><a href="/" class="btn btn-secondary">← 戻る</a></p>
</div>"""), 400

        # ===== 自動検出 =====
        site        = detect_site(page_data) or "不明"
        industry, _ = detect_industry(query_data)
        location    = detect_location(query_data)
        client_name = client or site
        period      = detect_period(date_data)

        # ===== チェック実行 =====
        findings   = run_all_checks(query_data, page_data, device_data, country_data, date_data, industry, site)
        score      = calculate_score(findings)
        benchmarks = build_benchmarks(query_data, device_data)

        # ===== 監査JSONの構築 =====
        audit_data = {
            "client":        client_name,
            "site":          site,
            "industry":      industry,
            "location":      location,
            "period":        period,
            "generated_at":  datetime.now().strftime("%Y-%m-%d"),
            "data_source":   "Google Search Console",
            "overall_score": score,
            "platforms": {
                "Google Search（現状オーガニック）": {
                    "score": score,
                    "budget_share": 100,
                }
            },
            "findings":   findings,
            "benchmarks": benchmarks,
        }

        # ===== レポート生成 =====
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_path = output_dir / f"sc-audit-data-{timestamp}.json"
        json_path.write_text(json.dumps(audit_data, ensure_ascii=False, indent=2), encoding="utf-8")

        md_path, html_path = generate_reports(audit_data, str(output_dir))

        # ===== メタデータ保存 =====
        counts_meta = count_by_severity(findings)
        meta = {
            "result_id":    result_id,
            "client":       client_name,
            "site":         site,
            "industry":     industry,
            "location":     location,
            "period":       period,
            "score":        score,
            "grade":        get_grade(score)[0],
            "critical":     counts_meta["critical"],
            "high":         counts_meta["high"],
            "medium":       counts_meta["medium"],
            "low":          counts_meta["low"],
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "md_file":      Path(md_path).name,
            "html_file":    Path(html_path).name,
            "json_file":    json_path.name,
        }
        (output_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    finally:
        if csv_dir:
            shutil.rmtree(str(csv_dir), ignore_errors=True)

    return redirect(url_for("result", result_id=result_id))


# ===== 結果ページ =====

@app.route("/result/<result_id>")
def result(result_id):
    result_dir = REPORTS_DIR / result_id
    meta_path  = result_dir / "meta.json"

    if not meta_path.exists():
        abort(404)

    meta       = json.loads(meta_path.read_text(encoding="utf-8"))
    score      = meta["score"]
    grade, label, color = get_grade(score)
    bar        = make_bar(score)

    # findings から件数を計算
    json_file = result_dir / meta["json_file"]
    audit_data = json.loads(json_file.read_text(encoding="utf-8"))
    counts     = count_by_severity(audit_data["findings"])

    # クイックウィン
    quick_wins = sorted(
        [f for f in audit_data["findings"] if f.get("severity", "").lower() in ("critical", "high") and f.get("failed")],
        key=lambda x: 0 if x.get("severity", "").lower() == "critical" else 1
    )

    # バッジ色
    sev_colors = {"critical": "#ef4444", "high": "#f97316", "medium": "#eab308", "low": "#3b82f6"}

    # クイックウィン HTML
    qw_html = ""
    for qw in quick_wins[:5]:
        sev     = qw.get("severity", "").lower()
        sc      = sev_colors.get(sev, "#94a3b8")
        name    = qw.get("check_name", "")
        impact  = qw.get("estimated_impact", "")
        platform = qw.get("platform", "")
        qw_html += f"""
<div style="padding:.75rem;border-left:3px solid {sc};margin-bottom:.5rem;background:#fafafa;border-radius:0 8px 8px 0">
  <span style="background:{sc};color:#fff;padding:.1rem .5rem;border-radius:4px;font-size:.75rem;font-weight:700">{sev.upper()}</span>
  <span style="margin-left:.5rem;font-weight:600">{platform}: {name}</span>
  {f'<div style="color:#64748b;font-size:.85rem;margin-top:.25rem">→ {impact}</div>' if impact else ''}
</div>"""

    body = f"""
<!-- スコアカード -->
<div class="card" style="text-align:center">
  <div style="font-size:.9rem;color:#64748b;margin-bottom:.5rem">{meta['client']} — {meta['site']}</div>
  <div style="font-size:4rem;font-weight:800;color:{color};line-height:1">{score}</div>
  <div style="font-size:1.5rem;color:#94a3b8">/100</div>
  <div style="display:inline-block;background:{color};color:#fff;padding:.4rem 1.5rem;border-radius:999px;font-weight:700;font-size:1.1rem;margin:.5rem 0">
    {grade}: {label}
  </div>
  <div style="font-size:1.5rem;letter-spacing:.1rem;color:{color};margin-top:.5rem">{bar}</div>
  <div style="margin-top:1rem;display:flex;justify-content:center;gap:1.5rem;flex-wrap:wrap">
    <span style="color:#ef4444;font-weight:700">🔴 Critical: {counts['critical']}件</span>
    <span style="color:#f97316;font-weight:700">🟠 High: {counts['high']}件</span>
    <span style="color:#eab308;font-weight:700">🟡 Medium: {counts['medium']}件</span>
    <span style="color:#3b82f6;font-weight:700">🔵 Low: {counts['low']}件</span>
  </div>
</div>

<!-- メタ情報 -->
<div class="card" style="display:grid;grid-template-columns:1fr 1fr;gap:.75rem;font-size:.9rem">
  <div><span style="color:#64748b">業種</span><br><strong>{meta['industry']}</strong></div>
  <div><span style="color:#64748b">分析期間</span><br><strong>{audit_data.get('period','—')}</strong></div>
  <div><span style="color:#64748b">データソース</span><br><strong>{audit_data.get('data_source','—')}</strong></div>
  <div><span style="color:#64748b">生成日</span><br><strong>{audit_data.get('generated_at','—')}</strong></div>
</div>

<!-- クイックウィン -->
<div class="card">
  <h3 style="margin-bottom:1rem">🏆 クイックウィン TOP 5</h3>
  {qw_html if qw_html else '<p style="color:#94a3b8">問題は検出されませんでした</p>'}
</div>

<!-- ダウンロード -->
<div class="card">
  <h3 style="margin-bottom:1rem">📥 レポートをダウンロード</h3>
  <div style="display:flex;gap:1rem;flex-wrap:wrap">
    <a href="/download/{result_id}/{meta['html_file']}" target="_blank" class="btn btn-primary">
      HTMLレポートを開く
    </a>
    <a href="/download/{result_id}/{meta['md_file']}" download class="btn btn-secondary">
      Markdown (.md)
    </a>
    <a href="/export/{result_id}/findings.csv" download class="btn btn-secondary">
      問題一覧 CSV
    </a>
    <a href="/download/{result_id}/{meta['json_file']}" download class="btn btn-secondary">
      JSONデータ
    </a>
  </div>
</div>

<!-- HTMLレポート プレビュー -->
<div class="card" style="padding:0;overflow:hidden">
  <div style="padding:1rem 1.5rem;border-bottom:1px solid #e2e8f0;font-weight:700">
    📄 レポートプレビュー
  </div>
  <iframe src="/download/{result_id}/{meta['html_file']}"
    style="width:100%;height:700px;border:none"
    title="監査レポート"></iframe>
</div>

<!-- 新しい分析 -->
<div style="text-align:center;margin:1.5rem 0">
  <a href="/" class="btn btn-green">新しい分析を開始する →</a>
</div>
"""
    return _page(f"結果 — {meta['client']}", body)


# ===== 履歴一覧 =====

def _load_all_meta():
    """全分析結果のメタデータを新しい順で返す"""
    metas = []
    for meta_path in REPORTS_DIR.glob("*/meta.json"):
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
            metas.append(m)
        except Exception:
            continue
    return sorted(metas, key=lambda x: x.get("generated_at", ""), reverse=True)


@app.route("/history")
def history():
    metas = _load_all_meta()
    sev_colors = {"critical": "#ef4444", "high": "#f97316", "medium": "#eab308", "low": "#3b82f6"}

    if not metas:
        rows_html = '<tr><td colspan="8" style="text-align:center;color:#94a3b8;padding:2rem">分析履歴はまだありません</td></tr>'
    else:
        rows_html = ""
        for m in metas:
            score = m.get("score", 0)
            grade, label, color = get_grade(score)
            rows_html += f"""
<tr onclick="location.href='/result/{m['result_id']}'" style="cursor:pointer">
  <td style="font-weight:600">{m.get('client','—')}</td>
  <td style="color:#64748b;font-size:.85rem">{m.get('site','—')}</td>
  <td>{m.get('industry','—')}</td>
  <td style="text-align:center">
    <span style="font-weight:800;color:{color}">{score}</span>
    <span style="font-size:.8rem;background:{color};color:#fff;padding:.1rem .4rem;border-radius:4px;margin-left:.25rem">{grade}</span>
  </td>
  <td style="text-align:center;color:{sev_colors['critical']};font-weight:700">{m.get('critical',0)}</td>
  <td style="text-align:center;color:{sev_colors['high']};font-weight:700">{m.get('high',0)}</td>
  <td style="color:#64748b;font-size:.85rem">{m.get('generated_at','—')}</td>
  <td>
    <a href="/result/{m['result_id']}" class="btn btn-secondary" style="padding:.3rem .75rem;font-size:.85rem">開く</a>
  </td>
</tr>"""

    body = f"""
<div class="card" style="padding:0;overflow:hidden">
  <div style="padding:1.25rem 1.5rem;border-bottom:1px solid #e2e8f0;display:flex;align-items:center;justify-content:space-between">
    <h2 style="font-size:1.2rem">📋 分析履歴一覧（{len(metas)}件）</h2>
    <a href="/history/export.csv" download="ads-audit-history.csv" class="btn btn-secondary" style="padding:.5rem 1rem;font-size:.9rem">
      CSVエクスポート
    </a>
  </div>
  <div style="overflow-x:auto">
    <table style="border-radius:0;box-shadow:none">
      <thead>
        <tr>
          <th>クライアント</th>
          <th>サイト</th>
          <th>業種</th>
          <th style="text-align:center">スコア</th>
          <th style="text-align:center">🔴 Critical</th>
          <th style="text-align:center">🟠 High</th>
          <th>生成日時</th>
          <th></th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>
  </div>
</div>

<div style="text-align:center;margin:1rem 0">
  <a href="/" class="btn btn-green">新しい分析を開始する →</a>
</div>
"""
    return _page("履歴一覧", body)


@app.route("/history/export.csv")
def history_export_csv():
    """全分析履歴をCSVでエクスポート"""
    metas = _load_all_meta()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "クライアント", "サイト", "業種", "地域", "分析期間",
        "スコア", "グレード", "Critical件数", "High件数", "Medium件数", "Low件数",
        "生成日時", "レポートID"
    ])
    for m in metas:
        grade = get_grade(m.get("score", 0))[0]
        writer.writerow([
            m.get("client", ""),
            m.get("site", ""),
            m.get("industry", ""),
            m.get("location", ""),
            m.get("period", ""),
            m.get("score", ""),
            grade,
            m.get("critical", 0),
            m.get("high", 0),
            m.get("medium", 0),
            m.get("low", 0),
            m.get("generated_at", ""),
            m.get("result_id", ""),
        ])

    output.seek(0)
    # BOM付きUTF-8でExcelでも文字化けしないように
    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=ads-audit-history.csv"}
    )


@app.route("/export/<result_id>/findings.csv")
def export_findings_csv(result_id):
    """特定分析の問題一覧をCSVでエクスポート"""
    safe_id   = result_id.replace("/", "").replace("..", "")
    meta_path = REPORTS_DIR / safe_id / "meta.json"
    if not meta_path.exists():
        abort(404)

    meta       = json.loads(meta_path.read_text(encoding="utf-8"))
    json_path  = REPORTS_DIR / safe_id / meta["json_file"]
    audit_data = json.loads(json_path.read_text(encoding="utf-8"))

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "チェックID", "プラットフォーム", "チェック項目",
        "重要度", "状態", "詳細", "推奨アクション", "改善見込み"
    ])
    for f in audit_data.get("findings", []):
        writer.writerow([
            f.get("check_id", ""),
            f.get("platform", ""),
            f.get("check_name", ""),
            f.get("severity", ""),
            "NG" if f.get("failed") else "OK",
            f.get("description", ""),
            f.get("action", ""),
            f.get("estimated_impact", ""),
        ])

    output.seek(0)
    client_slug  = meta.get("client", "audit").replace(" ", "_").replace("/", "")[:20]
    filename     = f"findings-{client_slug}.csv"
    encoded_name = quote(filename, encoding="utf-8")
    csv_bytes    = ("\ufeff" + output.getvalue()).encode("utf-8")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"}
    )


# ===== ファイル配信 =====

@app.route("/download/<result_id>/<filename>")
def download(result_id, filename):
    # パストラバーサル防止
    safe_id   = result_id.replace("/", "").replace("..", "")
    safe_name = Path(filename).name

    file_path = REPORTS_DIR / safe_id / safe_name
    if not file_path.exists():
        abort(404)

    # HTMLは as_attachment=False でブラウザ表示
    as_attachment = not safe_name.endswith(".html")
    return send_file(str(file_path), as_attachment=as_attachment, download_name=safe_name)


# ===== 起動 =====

if __name__ == "__main__":
    print()
    print("=" * 50)
    print("  Ads Audit JP — ローカルWebサーバー起動")
    print("=" * 50)
    print()
    print("  ブラウザで以下のURLを開いてください:")
    print()
    print("    http://localhost:5000")
    print()
    print("  終了するには Ctrl+C を押してください")
    print("=" * 50)
    print()
    app.run(host="127.0.0.1", port=5000, debug=False)
