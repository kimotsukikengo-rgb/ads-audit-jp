#!/usr/bin/env python3
"""
広告監査レポート生成スクリプト
Markdown + HTML形式の監査レポートを生成する
"""

import json
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Any

# === データ構造 ===

GRADE_TABLE = [
    (90, "A", "優秀", "#22c55e"),
    (75, "B", "良好", "#3b82f6"),
    (60, "C", "要注意", "#eab308"),
    (40, "D", "問題多数", "#f97316"),
    (0,  "F", "緊急", "#ef4444"),
]

SEVERITY_LABELS = {
    "critical": ("Critical", "🔴", "#ef4444"),
    "high": ("High", "🟠", "#f97316"),
    "medium": ("Medium", "🟡", "#eab308"),
    "low": ("Low", "🔵", "#3b82f6"),
}


def get_grade(score: float) -> tuple[str, str, str]:
    """スコアからグレード、ラベル、色を返す"""
    for threshold, grade, label, color in GRADE_TABLE:
        if score >= threshold:
            return grade, label, color
    return "F", "緊急", "#ef4444"


def make_bar(score: float, width: int = 10) -> str:
    """スコアからプログレスバー文字列を生成"""
    filled = round(score / 100 * width)
    return "█" * filled + "░" * (width - filled)


def count_by_severity(findings: list[dict]) -> dict[str, int]:
    """重要度別に件数を集計"""
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        sev = f.get("severity", "medium").lower()
        if sev in counts:
            counts[sev] += 1
    return counts


# === Markdown レポート生成 ===

def generate_markdown(audit_data: dict) -> str:
    """監査データからMarkdownレポートを生成"""
    now = datetime.now().strftime("%Y年%m月%d日 %H:%M")
    overall = audit_data.get("overall_score", 0)
    grade, label, _ = get_grade(overall)

    lines = [
        f"# 広告監査レポート",
        f"",
        f"**生成日時**: {now}  ",
        f"**対象期間**: {audit_data.get('period', '未指定')}  ",
        f"**業種**: {audit_data.get('industry', '未検出')}  ",
        f"",
        f"---",
        f"",
        f"## エグゼクティブサマリー",
        f"",
        f"### 広告健全性スコア: {overall:.0f}/100 ({grade}: {label})",
        f"",
    ]

    # プラットフォーム別サマリー
    platforms = audit_data.get("platforms", {})
    if platforms:
        lines.append("### プラットフォーム別スコア")
        lines.append("")
        lines.append("| プラットフォーム | スコア | グレード | 予算シェア | 状態 |")
        lines.append("|---|---|---|---|---|")
        for name, pdata in platforms.items():
            pscore = pdata.get("score", 0)
            pg, pl, _ = get_grade(pscore)
            share = pdata.get("budget_share", 0)
            bar = make_bar(pscore)
            lines.append(f"| {name} | {pscore:.0f}/100 | {pg} ({pl}) | {share:.0f}% | {bar} |")
        lines.append("")

    # 重要度別集計
    all_findings = audit_data.get("findings", [])
    counts = count_by_severity(all_findings)
    lines.append("### 検出された問題")
    lines.append("")
    for sev, (lbl, icon, _) in SEVERITY_LABELS.items():
        lines.append(f"- {icon} **{lbl}**: {counts[sev]}件")
    lines.append("")

    # クイックウィン
    quick_wins = [f for f in all_findings if f.get("severity", "").lower() in ("critical", "high")]
    quick_wins.sort(key=lambda x: 0 if x.get("severity", "").lower() == "critical" else 1)
    if quick_wins:
        lines.append("### クイックウィン TOP 5")
        lines.append("")
        for i, qw in enumerate(quick_wins[:5], 1):
            sev = qw.get("severity", "Medium")
            platform = qw.get("platform", "")
            desc = qw.get("description", "")
            impact = qw.get("estimated_impact", "")
            lines.append(f"{i}. **[{sev}] {platform}**: {desc}")
            if impact:
                lines.append(f"   → 改善見込み: {impact}")
        lines.append("")

    lines.append("---")
    lines.append("")

    # プラットフォーム別詳細
    lines.append("## プラットフォーム別詳細")
    lines.append("")
    for name, pdata in platforms.items():
        pscore = pdata.get("score", 0)
        pg, pl, _ = get_grade(pscore)
        lines.append(f"### {name} — {pscore:.0f}/100 ({pg})")
        lines.append("")
        pfindings = [f for f in all_findings if f.get("platform") == name]
        if pfindings:
            lines.append("| ID | 重要度 | チェック項目 | 状態 | 推奨アクション |")
            lines.append("|---|---|---|---|---|")
            for f in pfindings:
                fid = f.get("check_id", "")
                sev = f.get("severity", "")
                item = f.get("check_name", "")
                status = "❌ NG" if f.get("failed") else "✅ OK"
                action = f.get("action", "-")
                lines.append(f"| {fid} | {sev} | {item} | {status} | {action} |")
            lines.append("")
        else:
            lines.append("データなし")
            lines.append("")

    # アクションプラン
    lines.append("---")
    lines.append("")
    lines.append("## 優先度別アクションプラン")
    lines.append("")
    for sev in ("critical", "high", "medium", "low"):
        lbl, icon, _ = SEVERITY_LABELS[sev]
        sev_findings = [f for f in all_findings if f.get("severity", "").lower() == sev and f.get("failed")]
        if sev_findings:
            deadline = {"critical": "即時", "high": "7日以内", "medium": "30日以内", "low": "バックログ"}[sev]
            lines.append(f"### {icon} {lbl}（対応期限: {deadline}）")
            lines.append("")
            for f in sev_findings:
                lines.append(f"- [ ] **{f.get('platform', '')} {f.get('check_id', '')}**: {f.get('description', '')}")
                if f.get("action"):
                    lines.append(f"  - アクション: {f['action']}")
                if f.get("estimated_impact"):
                    lines.append(f"  - 改善見込み: {f['estimated_impact']}")
            lines.append("")

    # ベンチマーク比較
    benchmarks = audit_data.get("benchmarks", {})
    if benchmarks:
        lines.append("---")
        lines.append("")
        lines.append("## 業界ベンチマークとの比較")
        lines.append("")
        lines.append("| 指標 | 現在値 | 業界平均 | 差異 |")
        lines.append("|---|---|---|---|")
        for metric, data in benchmarks.items():
            current = data.get("current", "-")
            avg = data.get("average", "-")
            diff = data.get("diff", "-")
            lines.append(f"| {metric} | {current} | {avg} | {diff} |")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*本レポートは Ads Audit JP スキルにより自動生成されました（{now}）*")

    return "\n".join(lines)


# === HTML レポート生成 ===

def generate_html(audit_data: dict) -> str:
    """監査データからHTMLレポートを生成"""
    now = datetime.now().strftime("%Y年%m月%d日 %H:%M")
    overall = audit_data.get("overall_score", 0)
    grade, label, grade_color = get_grade(overall)

    platforms = audit_data.get("platforms", {})
    all_findings = audit_data.get("findings", [])
    counts = count_by_severity(all_findings)

    # プラットフォーム別カード
    platform_cards = ""
    for name, pdata in platforms.items():
        pscore = pdata.get("score", 0)
        pg, pl, pc = get_grade(pscore)
        share = pdata.get("budget_share", 0)
        platform_cards += f"""
        <div class="platform-card">
            <h3>{name}</h3>
            <div class="score" style="color:{pc}">{pscore:.0f}<span class="score-max">/100</span></div>
            <div class="grade" style="background:{pc}">{pg}</div>
            <div class="progress-bar">
                <div class="progress-fill" style="width:{pscore}%;background:{pc}"></div>
            </div>
            <div class="budget-share">予算シェア: {share:.0f}%</div>
        </div>"""

    # 問題一覧テーブル
    findings_rows = ""
    failed_findings = [f for f in all_findings if f.get("failed")]
    failed_findings.sort(key=lambda x: {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(x.get("severity", "medium").lower(), 2))
    for f in failed_findings:
        sev = f.get("severity", "Medium").lower()
        _, icon, sev_color = SEVERITY_LABELS.get(sev, ("Medium", "🟡", "#eab308"))
        findings_rows += f"""
            <tr>
                <td>{f.get('check_id', '')}</td>
                <td><span class="severity-badge" style="background:{sev_color}">{icon} {sev.capitalize()}</span></td>
                <td>{f.get('platform', '')}</td>
                <td>{f.get('check_name', '')}</td>
                <td>{f.get('description', '')}</td>
                <td>{f.get('action', '-')}</td>
                <td>{f.get('estimated_impact', '-')}</td>
            </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>広告監査レポート — {now}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Hiragino Kaku Gothic ProN", "Noto Sans JP", sans-serif; background: #f8fafc; color: #1e293b; line-height: 1.6; }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 2rem; }}
        header {{ text-align: center; padding: 3rem 0; }}
        header h1 {{ font-size: 2rem; margin-bottom: 0.5rem; }}
        .meta {{ color: #64748b; font-size: 0.9rem; }}
        .overall-score {{ text-align: center; padding: 2rem; margin: 2rem 0; background: white; border-radius: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .overall-score .score-number {{ font-size: 5rem; font-weight: 700; color: {grade_color}; }}
        .overall-score .score-max {{ font-size: 2rem; color: #94a3b8; }}
        .overall-score .grade-badge {{ display: inline-block; padding: 0.5rem 2rem; border-radius: 9999px; background: {grade_color}; color: white; font-size: 1.5rem; font-weight: 700; margin-top: 0.5rem; }}
        .summary-cards {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin: 2rem 0; }}
        .summary-card {{ background: white; padding: 1.5rem; border-radius: 12px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .summary-card .count {{ font-size: 2.5rem; font-weight: 700; }}
        .summary-card .label {{ color: #64748b; font-size: 0.85rem; }}
        .platforms {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin: 2rem 0; }}
        .platform-card {{ background: white; padding: 1.5rem; border-radius: 12px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .platform-card h3 {{ margin-bottom: 0.5rem; font-size: 1rem; }}
        .platform-card .score {{ font-size: 2.5rem; font-weight: 700; }}
        .platform-card .score-max {{ font-size: 1rem; color: #94a3b8; }}
        .platform-card .grade {{ display: inline-block; padding: 0.25rem 1rem; border-radius: 9999px; color: white; font-weight: 700; font-size: 0.85rem; margin: 0.5rem 0; }}
        .progress-bar {{ height: 8px; background: #e2e8f0; border-radius: 4px; overflow: hidden; margin: 0.5rem 0; }}
        .progress-fill {{ height: 100%; border-radius: 4px; transition: width 0.5s; }}
        .budget-share {{ color: #64748b; font-size: 0.8rem; }}
        section {{ margin: 3rem 0; }}
        section h2 {{ font-size: 1.5rem; margin-bottom: 1rem; padding-bottom: 0.5rem; border-bottom: 2px solid #e2e8f0; }}
        table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 12px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        th {{ background: #1e293b; color: white; padding: 0.75rem 1rem; text-align: left; font-size: 0.85rem; }}
        td {{ padding: 0.75rem 1rem; border-bottom: 1px solid #e2e8f0; font-size: 0.85rem; }}
        tr:hover {{ background: #f1f5f9; }}
        .severity-badge {{ display: inline-block; padding: 0.2rem 0.6rem; border-radius: 9999px; color: white; font-size: 0.75rem; font-weight: 600; white-space: nowrap; }}
        footer {{ text-align: center; padding: 2rem 0; color: #94a3b8; font-size: 0.8rem; border-top: 1px solid #e2e8f0; margin-top: 3rem; }}
        @media print {{ body {{ background: white; }} .container {{ max-width: 100%; }} }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>広告監査レポート</h1>
            <div class="meta">
                生成日時: {now} ｜ 対象期間: {audit_data.get('period', '未指定')} ｜ 業種: {audit_data.get('industry', '未検出')}
            </div>
        </header>

        <div class="overall-score">
            <div>広告健全性スコア</div>
            <div class="score-number">{overall:.0f}<span class="score-max">/100</span></div>
            <div><span class="grade-badge">{grade}: {label}</span></div>
        </div>

        <div class="summary-cards">
            <div class="summary-card">
                <div class="count" style="color:#ef4444">{counts['critical']}</div>
                <div class="label">🔴 Critical</div>
            </div>
            <div class="summary-card">
                <div class="count" style="color:#f97316">{counts['high']}</div>
                <div class="label">🟠 High</div>
            </div>
            <div class="summary-card">
                <div class="count" style="color:#eab308">{counts['medium']}</div>
                <div class="label">🟡 Medium</div>
            </div>
            <div class="summary-card">
                <div class="count" style="color:#3b82f6">{counts['low']}</div>
                <div class="label">🔵 Low</div>
            </div>
        </div>

        <section>
            <h2>プラットフォーム別スコア</h2>
            <div class="platforms">{platform_cards}</div>
        </section>

        <section>
            <h2>検出された問題一覧</h2>
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>重要度</th>
                        <th>プラットフォーム</th>
                        <th>チェック項目</th>
                        <th>詳細</th>
                        <th>推奨アクション</th>
                        <th>改善見込み</th>
                    </tr>
                </thead>
                <tbody>{findings_rows}</tbody>
            </table>
        </section>

        <footer>
            本レポートは Ads Audit JP スキルにより自動生成されました（{now}）
        </footer>
    </div>
</body>
</html>"""

    return html


# === メイン処理 ===

def generate_reports(audit_data: dict, output_dir: str = ".") -> tuple[str, str]:
    """監査データからMarkdownとHTMLレポートを生成してファイルに書き出す"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    md_content = generate_markdown(audit_data)
    md_path = output_path / f"ads-audit-report-{timestamp}.md"
    md_path.write_text(md_content, encoding="utf-8")

    html_content = generate_html(audit_data)
    html_path = output_path / f"ads-audit-report-{timestamp}.html"
    html_path.write_text(html_content, encoding="utf-8")

    return str(md_path), str(html_path)


def main():
    """CLI エントリポイント。JSON ファイルパスを引数に取る"""
    if len(sys.argv) < 2:
        print("使用方法: python generate_report.py <audit_data.json> [output_dir]")
        print("")
        print("  audit_data.json: 監査結果のJSONファイル")
        print("  output_dir:      レポート出力先ディレクトリ（デフォルト: カレント）")
        sys.exit(1)

    json_path = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "."

    with open(json_path, "r", encoding="utf-8") as f:
        audit_data = json.load(f)

    md_path, html_path = generate_reports(audit_data, output_dir)
    print(f"Markdown レポート: {md_path}")
    print(f"HTML レポート:     {html_path}")


if __name__ == "__main__":
    main()
