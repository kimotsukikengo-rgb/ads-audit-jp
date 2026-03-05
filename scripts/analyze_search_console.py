#!/usr/bin/env python3
"""
Google Search Console CSVエクスポート分析ツール
CSVデータを自動解析して広告監査レポートを生成する

使用方法:
  python3 analyze_search_console.py <csv_dir> [--client 名前] [--site example.com] [--output ./reports]
"""

import csv
import json
import re
import sys
import argparse
import unicodedata
from pathlib import Path
from datetime import datetime, date

# generate_report.py を同ディレクトリからインポート
sys.path.insert(0, str(Path(__file__).parent))
from generate_report import generate_reports, get_grade, make_bar, count_by_severity


# ===== 業種検出シグナル =====

INDUSTRY_SIGNALS = {
    "医療・福祉": ["デイサービス", "クリニック", "病院", "介護", "福祉", "療育", "放課後", "児童", "発達", "障害"],
    "教育・スクール": ["塾", "スクール", "学習", "教室", "受験", "英語", "プログラミング", "資格"],
    "地域サービス": ["美容院", "美容室", "整体", "エステ", "サロン", "マッサージ", "接骨院"],
    "EC/通販": ["購入", "通販", "商品", "送料無料", "ショップ", "販売"],
    "不動産": ["物件", "賃貸", "マンション", "土地", "不動産", "中古"],
    "人材・求人": ["求人", "転職", "採用", "バイト", "アルバイト", "正社員", "パート"],
    "SaaS/IT": ["ツール", "システム", "ソフト", "アプリ", "クラウド", "DX"],
    "金融・保険": ["保険", "融資", "ローン", "投資", "金融", "FX"],
    "飲食": ["レストラン", "カフェ", "居酒屋", "ランチ", "ディナー", "料理"],
    "美容医療": ["美容外科", "クリニック", "脱毛", "整形", "美容皮膚科"],
}

# ===== 地域名パターン =====

PREFECTURE_PATTERN = re.compile(
    r"(北海道|青森|岩手|宮城|秋田|山形|福島|茨城|栃木|群馬|埼玉|千葉|東京|神奈川|"
    r"新潟|富山|石川|福井|山梨|長野|岐阜|静岡|愛知|三重|滋賀|京都|大阪|兵庫|奈良|"
    r"和歌山|鳥取|島根|岡山|広島|山口|徳島|香川|愛媛|高知|福岡|佐賀|長崎|熊本|"
    r"大分|宮崎|鹿児島|沖縄)"
)

# ===== CSV 列名マッピング =====

COLUMN_MAPS = {
    "query":       ["上位のクエリ", "クエリ", "query", "Query", "top queries"],
    "page":        ["上位のページ", "ページ", "page", "Page", "top pages"],
    "clicks":      ["クリック数", "clicks", "Clicks"],
    "impressions": ["表示回数", "impressions", "Impressions"],
    "ctr":         ["CTR", "ctr"],
    "position":    ["掲載順位", "position", "Position"],
    "device":      ["デバイス", "device", "Device"],
    "country":     ["国", "country", "Country"],
}

SEVERITY_WEIGHTS = {
    "critical": 15,
    "high": 10,
    "medium": 5,
    "low": 2.5,
}


# ===== CSV ユーティリティ =====

def find_column(headers, candidates):
    """ヘッダーリストから列名を見つける（大文字小文字無視）"""
    headers_lower = [h.strip().lower() for h in headers]
    for c in candidates:
        if c.lower() in headers_lower:
            return headers[headers_lower.index(c.lower())]
    return None


def parse_ctr(value):
    """CTR値をfloatに変換 ("4.2%" → 0.042, "0.042" → 0.042)"""
    value = str(value).strip()
    if value.endswith("%"):
        try:
            return float(value.rstrip("%")) / 100
        except ValueError:
            return 0.0
    try:
        v = float(value)
        return v / 100 if v > 1 else v
    except ValueError:
        return 0.0


def read_csv_file(filepath):
    """CSVファイルを読み込んでdictのリストを返す（複数エンコーディング対応）"""
    for encoding in ["utf-8-sig", "utf-8", "shift-jis", "cp932"]:
        try:
            with open(filepath, encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                if rows:
                    return rows
        except (UnicodeDecodeError, Exception):
            continue
    return []


def parse_csvs(csv_dir):
    """ディレクトリ内のSearch Console CSVを全て読み込む"""
    data = {"query": [], "page": [], "device": [], "country": [], "date": []}

    file_patterns = {
        "query":   ["クエリ", "query", "queries", "検索クエリ"],
        "page":    ["ページ", "page", "pages"],
        "device":  ["デバイス", "device", "devices"],
        "country": ["国", "country", "countries"],
        "date":    ["日付", "date", "dates", "時間", "time"],
    }

    for csv_file in sorted(csv_dir.glob("*.csv")):
        # macOS は NFD、Pythonリテラルは NFC のため正規化して比較
        name_lower = unicodedata.normalize("NFC", csv_file.stem).lower()
        for data_type, patterns in file_patterns.items():
            if any(unicodedata.normalize("NFC", p).lower() in name_lower for p in patterns):
                rows = read_csv_file(csv_file)
                if rows:
                    data[data_type] = rows
                    print(f"  読み込み: {csv_file.name} → {data_type} ({len(rows)}行)")
                break

    return data


# ===== データ正規化 =====

def normalize_query_data(rows):
    """クエリデータを正規化（列名統一、型変換）"""
    if not rows:
        return []
    headers = list(rows[0].keys())
    query_col   = find_column(headers, COLUMN_MAPS["query"])
    clicks_col  = find_column(headers, COLUMN_MAPS["clicks"])
    imp_col     = find_column(headers, COLUMN_MAPS["impressions"])
    ctr_col     = find_column(headers, COLUMN_MAPS["ctr"])
    pos_col     = find_column(headers, COLUMN_MAPS["position"])

    normalized = []
    for row in rows:
        try:
            normalized.append({
                "query":       row.get(query_col, "").strip() if query_col else "",
                "clicks":      int(float(row.get(clicks_col, 0))) if clicks_col else 0,
                "impressions": int(float(row.get(imp_col, 0))) if imp_col else 0,
                "ctr":         parse_ctr(row.get(ctr_col, "0")) if ctr_col else 0.0,
                "position":    float(row.get(pos_col, 0)) if pos_col else 0.0,
            })
        except (ValueError, TypeError):
            continue
    return [r for r in normalized if r["query"]]


def normalize_page_data(rows):
    """ページデータを正規化"""
    if not rows:
        return []
    headers = list(rows[0].keys())
    page_col    = find_column(headers, COLUMN_MAPS["page"])
    clicks_col  = find_column(headers, COLUMN_MAPS["clicks"])
    imp_col     = find_column(headers, COLUMN_MAPS["impressions"])
    ctr_col     = find_column(headers, COLUMN_MAPS["ctr"])
    pos_col     = find_column(headers, COLUMN_MAPS["position"])

    normalized = []
    for row in rows:
        try:
            normalized.append({
                "page":        row.get(page_col, "").strip() if page_col else "",
                "clicks":      int(float(row.get(clicks_col, 0))) if clicks_col else 0,
                "impressions": int(float(row.get(imp_col, 0))) if imp_col else 0,
                "ctr":         parse_ctr(row.get(ctr_col, "0")) if ctr_col else 0.0,
                "position":    float(row.get(pos_col, 0)) if pos_col else 0.0,
            })
        except (ValueError, TypeError):
            continue
    return [r for r in normalized if r["page"]]


def normalize_device_data(rows):
    """デバイスデータを正規化"""
    if not rows:
        return []
    headers = list(rows[0].keys())
    device_col  = find_column(headers, COLUMN_MAPS["device"])
    clicks_col  = find_column(headers, COLUMN_MAPS["clicks"])
    imp_col     = find_column(headers, COLUMN_MAPS["impressions"])
    ctr_col     = find_column(headers, COLUMN_MAPS["ctr"])
    pos_col     = find_column(headers, COLUMN_MAPS["position"])

    normalized = []
    for row in rows:
        try:
            normalized.append({
                "device":      row.get(device_col, "").strip() if device_col else "",
                "clicks":      int(float(row.get(clicks_col, 0))) if clicks_col else 0,
                "impressions": int(float(row.get(imp_col, 0))) if imp_col else 0,
                "ctr":         parse_ctr(row.get(ctr_col, "0")) if ctr_col else 0.0,
                "position":    float(row.get(pos_col, 0)) if pos_col else 0.0,
            })
        except (ValueError, TypeError):
            continue
    return [r for r in normalized if r["device"]]


def normalize_country_data(rows):
    """国データを正規化"""
    if not rows:
        return []
    headers = list(rows[0].keys())
    country_col = find_column(headers, COLUMN_MAPS["country"])
    clicks_col  = find_column(headers, COLUMN_MAPS["clicks"])
    imp_col     = find_column(headers, COLUMN_MAPS["impressions"])
    ctr_col     = find_column(headers, COLUMN_MAPS["ctr"])

    normalized = []
    for row in rows:
        try:
            normalized.append({
                "country":     row.get(country_col, "").strip() if country_col else "",
                "clicks":      int(float(row.get(clicks_col, 0))) if clicks_col else 0,
                "impressions": int(float(row.get(imp_col, 0))) if imp_col else 0,
                "ctr":         parse_ctr(row.get(ctr_col, "0")) if ctr_col else 0.0,
            })
        except (ValueError, TypeError):
            continue
    return [r for r in normalized if r["country"]]


# ===== 自動検出 =====

def detect_industry(query_data):
    """キーワードから業種を自動判定。(industry_name, industry_key)を返す"""
    if not query_data:
        return "地域サービス（一般）", "地域サービス"

    keyword_counts = {}
    for industry, signals in INDUSTRY_SIGNALS.items():
        weighted = 0
        for row in query_data:
            for signal in signals:
                if signal.lower() in row["query"].lower():
                    weighted += row["impressions"] + 1  # +1 で ゼロでも検出
        keyword_counts[industry] = weighted

    if not any(keyword_counts.values()):
        return "地域サービス（一般）", "地域サービス"

    detected = max(keyword_counts, key=keyword_counts.get)
    return detected, detected


def detect_location(query_data):
    """クエリから地域（都道府県）を推定"""
    location_counts = {}
    for row in query_data:
        matches = PREFECTURE_PATTERN.findall(row["query"])
        for m in matches:
            location_counts[m] = location_counts.get(m, 0) + row["impressions"]

    if not location_counts:
        return "全国"

    top_location = max(location_counts, key=location_counts.get)
    return f"{top_location}県"


def detect_site(page_data):
    """ページURLからサイトドメインを推定"""
    for row in page_data:
        url = row.get("page", "")
        match = re.search(r"https?://([^/]+)", url)
        if match:
            return match.group(1)
    return "不明"


def detect_brand_keywords(query_data, site):
    """ブランド関連キーワードを検出"""
    # ドメインからブランド候補を抽出
    domain_parts = site.replace("www.", "").split(".")
    brand_candidates = [p for p in domain_parts if len(p) > 3 and p not in ("com", "jp", "net", "co", "org")]

    brand_queries = []
    for row in query_data:
        for brand in brand_candidates:
            if brand.lower() in row["query"].lower():
                brand_queries.append(row)
                break

    return brand_queries


def detect_category_keywords(query_data, industry):
    """カテゴリ×エリア系の重要キーワードを検出"""
    signals = INDUSTRY_SIGNALS.get(industry, [])

    category_queries = []
    for row in query_data:
        has_industry = any(s.lower() in row["query"].lower() for s in signals)
        has_location = bool(PREFECTURE_PATTERN.search(row["query"]))
        has_city     = any(city in row["query"] for city in ["市", "区", "町", "村"])

        if has_industry and (has_location or has_city):
            category_queries.append(row)

    return category_queries


def detect_period(date_data):
    """日付データからデータ期間を推定"""
    if date_data:
        headers = list(date_data[0].keys())
        date_col = find_column(headers, ["日付", "date", "Date"])
        if date_col:
            dates = []
            for row in date_data:
                d = row.get(date_col, "")
                if len(d) >= 7:
                    dates.append(d[:10])

            if dates:
                sorted_dates = sorted(dates)
                start = sorted_dates[0]
                end   = sorted_dates[-1]

                def fmt(d):
                    try:
                        dt = date.fromisoformat(d)
                        return f"{dt.year}年{dt.month}月{dt.day}日"
                    except Exception:
                        return d

                return f"{fmt(start)}〜{fmt(end)}"

    today = date.today()
    return f"（過去3ヶ月相当）〜{today.year}年{today.month}月"


# ===== チェック関数群 =====

def check_sc01_brand_ranking(query_data, site):
    """SC-01: ブランド指名検索の順位確認"""
    brand_queries = detect_brand_keywords(query_data, site)

    if not brand_queries:
        return {
            "check_id": "SC-01",
            "platform": "Google Search",
            "check_name": "ブランド指名検索の順位",
            "severity": "high",
            "failed": True,
            "description": "ブランド名に関連するクエリが検出されませんでした。ブランド認知度が低い可能性があります",
            "action": "ブランドキャンペーン設定と知名度向上コンテンツの作成を検討",
            "estimated_impact": "ブランド認知の計測開始",
        }

    avg_position = sum(r["position"] for r in brand_queries) / len(brand_queries)
    top_brand = max(brand_queries, key=lambda x: x["impressions"])

    if avg_position > 10:
        return {
            "check_id": "SC-01",
            "platform": "Google Search",
            "check_name": "ブランド指名検索の順位",
            "severity": "critical",
            "failed": True,
            "description": f"「{top_brand['query']}」等のブランドKWで平均{avg_position:.0f}位。ブランド認知があっても自社が見つからない状態",
            "action": "ブランドキャンペーンを即時設定（月¥1〜2万で解決可能）",
            "estimated_impact": f"ブランド検索での表示シェア {avg_position:.0f}位→1位",
        }
    elif avg_position > 3:
        return {
            "check_id": "SC-01",
            "platform": "Google Search",
            "check_name": "ブランド指名検索の順位",
            "severity": "high",
            "failed": True,
            "description": f"ブランドKWで平均{avg_position:.1f}位。競合に上位表示を奪われるリスクあり",
            "action": "ブランドキャンペーンで1位を確保（入札単価を低めに設定可能）",
            "estimated_impact": "ブランド流入 +30〜50%増加",
        }
    else:
        return {
            "check_id": "SC-01",
            "platform": "Google Search",
            "check_name": "ブランド指名検索の順位",
            "severity": "low",
            "failed": False,
            "description": f"ブランドKWで平均{avg_position:.1f}位。良好な状態です",
            "action": "現状維持。ブランドキャンペーンで防衛的入札も検討",
            "estimated_impact": "競合からの防衛",
        }


def check_sc02_category_ranking(query_data, industry):
    """SC-02: エリア×カテゴリKWの順位確認"""
    category_queries = detect_category_keywords(query_data, industry)

    if not category_queries:
        # フォールバック: 業種シグナルが含まれるクエリ全般
        signals = INDUSTRY_SIGNALS.get(industry, [])
        category_queries = [r for r in query_data if any(s.lower() in r["query"].lower() for s in signals)]

    if not category_queries:
        return None

    top_kws     = sorted(category_queries, key=lambda x: x["impressions"], reverse=True)[:5]
    avg_position = sum(r["position"] for r in top_kws) / len(top_kws)
    total_imp   = sum(r["impressions"] for r in top_kws)
    top_kw      = top_kws[0]

    if avg_position > 10 and total_imp > 50:
        return {
            "check_id": "SC-02",
            "platform": "Google Search",
            "check_name": "エリア×カテゴリ検索の順位不足",
            "severity": "critical",
            "failed": True,
            "description": f"「{top_kw['query']}」で{top_kw['position']:.0f}位・{top_kw['clicks']}クリック。ユーザーが施設を探す最重要KWで上位表示できていない",
            "action": "エリア×カテゴリキャンペーンの即時出稿",
            "estimated_impact": "月間問い合わせ数 5〜15件増加見込み",
        }
    elif avg_position > 5:
        return {
            "check_id": "SC-02",
            "platform": "Google Search",
            "check_name": "エリア×カテゴリ検索の順位不足",
            "severity": "high",
            "failed": True,
            "description": f"カテゴリKWで平均{avg_position:.1f}位。広告出稿で1〜3位確保が可能",
            "action": "検索広告でカテゴリ×エリアKWに出稿",
            "estimated_impact": "月間クリック数 20〜50%増加",
        }
    else:
        return {
            "check_id": "SC-02",
            "platform": "Google Search",
            "check_name": "エリア×カテゴリ検索の順位",
            "severity": "low",
            "failed": False,
            "description": f"カテゴリKWで平均{avg_position:.1f}位。SEO順位は良好",
            "action": "広告で上位固定を狙い、競合対策を強化",
            "estimated_impact": "安定したトップ表示",
        }


def check_sc03_cv_tracking():
    """SC-03: コンバージョン計測確認（SCデータのみの場合は常に要確認）"""
    return {
        "check_id": "SC-03",
        "platform": "Webサイト",
        "check_name": "コンバージョン計測未設定",
        "severity": "critical",
        "failed": True,
        "description": "Google Ads が未出稿のため問い合わせCVの計測データがゼロ。広告出稿時に自動入札が機能しない",
        "action": "Google Tag / GA4 の問い合わせフォームCV設定を先行実施",
        "estimated_impact": "自動入札の最適化精度向上",
    }


def check_sc04_low_ctr_pages(page_data):
    """SC-04: CTRが低いページの検出"""
    low_ctr_pages = [p for p in page_data if p["ctr"] < 0.01 and p["impressions"] > 200]

    if not low_ctr_pages:
        return None

    worst = max(low_ctr_pages, key=lambda x: x["impressions"])
    path  = re.sub(r"https?://[^/]+", "", worst["page"]) or "/"

    return {
        "check_id": "SC-04",
        "platform": "Webサイト",
        "check_name": "低CTRページの存在",
        "severity": "high",
        "failed": True,
        "description": (
            f"{path} が{worst['impressions']}表示に対しCTR {worst['ctr']*100:.2f}%"
            f"（クリック{worst['clicks']}件）。タイトル・メタディスクリプションが検索意図と不一致の可能性"
        ),
        "action": "タイトルタグを業種とエリア名を含む形に変更（例：「サービス名｜○○県の○○」）",
        "estimated_impact": (
            f"CTR {worst['ctr']*100:.2f}% → 2〜3%改善"
            f"（月+{max(1, worst['impressions']//50)}〜{max(2, worst['impressions']//30)}クリック）"
        ),
    }


def check_sc05_mobile_ctr(device_data):
    """SC-05: モバイルCTRとPCのCTR比較"""
    if not device_data:
        return None

    mobile_data  = next((d for d in device_data if "mobile" in d["device"].lower() or "スマートフォン" in d["device"]), None)
    desktop_data = next((d for d in device_data if "desktop" in d["device"].lower() or "pc" in d["device"].lower() or "パソコン" in d["device"]), None)

    if not mobile_data or not desktop_data:
        return None

    mobile_ctr    = mobile_data["ctr"]
    desktop_ctr   = desktop_data["ctr"]
    mobile_clicks  = mobile_data["clicks"]
    desktop_clicks = desktop_data["clicks"]
    total_clicks   = mobile_clicks + desktop_clicks
    mobile_ratio   = mobile_clicks / total_clicks if total_clicks > 0 else 0

    failed = mobile_ctr < desktop_ctr * 0.7 and mobile_clicks > 30 and desktop_clicks > 30

    return {
        "check_id": "SC-05",
        "platform": "Webサイト",
        "check_name": "モバイル最適化",
        "severity": "high" if failed else "low",
        "failed": failed,
        "description": (
            f"モバイル比率{mobile_ratio*100:.1f}%（{mobile_clicks}/{total_clicks}クリック）。"
            f"モバイルCTR {mobile_ctr*100:.2f}% vs PC {desktop_ctr*100:.2f}%"
            f"{'で差があり改善余地あり' if failed else 'で許容範囲'}"
        ),
        "action": "モバイルでの問い合わせボタンのタップしやすさを確認",
        "estimated_impact": "CTR 0.5〜1%改善",
    }


def check_sc06_yahoo_missing():
    """SC-06: Yahoo!広告 未出稿（SCデータのみの場合は常に推奨）"""
    return {
        "check_id": "SC-06",
        "platform": "Google Search",
        "check_name": "Yahoo!広告 未出稿",
        "severity": "high",
        "failed": True,
        "description": "Yahoo!広告が未出稿でリーチ損失。日本ではYahoo!検索シェアが15〜20%あり、地方・高齢者層での利用率が特に高い",
        "action": "Google AdsのキャンペーンをインポートしてYahoo!広告を設定",
        "estimated_impact": "検索カバレッジ 15〜20%拡大",
    }


def check_sc07_high_imp_zero_click(query_data):
    """SC-07: 表示回数が多いのにクリックゼロのKW"""
    zero_click_high_imp = [r for r in query_data if r["impressions"] > 500 and r["clicks"] == 0]

    if not zero_click_high_imp:
        return None

    total_lost_imp = sum(r["impressions"] for r in zero_click_high_imp)
    top_kw = max(zero_click_high_imp, key=lambda x: x["impressions"])

    return {
        "check_id": "SC-07",
        "platform": "Google Search",
        "check_name": "高表示・無クリックKWの機会損失",
        "severity": "high",
        "failed": True,
        "description": (
            f"「{top_kw['query']}」は{top_kw['impressions']}表示・0クリック。"
            f"{len(zero_click_high_imp)}件のKWで計{total_lost_imp}表示が無駄になっている"
        ),
        "action": "これらKWの広告出稿またはランディングページのタイトル最適化",
        "estimated_impact": f"月間潜在リーチ {total_lost_imp}件から問い合わせ獲得",
    }


def check_sc08_avg_position(query_data):
    """SC-08: 全体平均順位のベンチマーク比較"""
    if not query_data:
        return None

    total_imp = sum(r["impressions"] for r in query_data)
    if total_imp == 0:
        return None

    weighted_pos = sum(r["position"] * r["impressions"] for r in query_data) / total_imp

    if weighted_pos > 20:
        return {
            "check_id": "SC-08",
            "platform": "Google Search",
            "check_name": "平均順位ベンチマーク未達",
            "severity": "medium",
            "failed": True,
            "description": f"全体平均順位 {weighted_pos:.1f}位（表示回数重み付き）。上位20位外が多くSEO改善が必要",
            "action": "コンテンツSEOの強化と広告補完で上位固定を目指す",
            "estimated_impact": "平均順位10位以内への改善で流入2倍以上の可能性",
        }
    elif weighted_pos > 15:
        return {
            "check_id": "SC-08",
            "platform": "Google Search",
            "check_name": "平均順位ベンチマーク未達",
            "severity": "medium",
            "failed": True,
            "description": f"全体平均順位 {weighted_pos:.1f}位。ベンチマーク（15位以内）をわずかに下回る",
            "action": "主要KWのコンテンツ見直しと内部リンク強化",
            "estimated_impact": "流入数 20〜40%増加の可能性",
        }
    else:
        return {
            "check_id": "SC-08",
            "platform": "Google Search",
            "check_name": "平均順位（良好）",
            "severity": "low",
            "failed": False,
            "description": f"全体平均順位 {weighted_pos:.1f}位。良好なSEO状態",
            "action": "維持しながら広告でさらに上位を固定",
            "estimated_impact": "SEO×広告の相乗効果",
        }


def check_sc09_overall_ctr(query_data):
    """SC-09: 全体CTRのベンチマーク比較"""
    if not query_data:
        return None

    total_clicks = sum(r["clicks"] for r in query_data)
    total_imp    = sum(r["impressions"] for r in query_data)

    if total_imp == 0:
        return None

    overall_ctr = total_clicks / total_imp

    if overall_ctr < 0.02:
        return {
            "check_id": "SC-09",
            "platform": "Google Search",
            "check_name": "全体CTRベンチマーク未達",
            "severity": "medium",
            "failed": True,
            "description": (
                f"全体CTR {overall_ctr*100:.2f}%。"
                f"業界ベンチマーク（2%以上）を下回る。タイトル・スニペットの改善余地あり"
            ),
            "action": "検索結果に表示されるタイトルとメタディスクリプションの最適化",
            "estimated_impact": f"CTR 1%改善で月+{max(1, total_imp//100)}クリック",
        }

    return {
        "check_id": "SC-09",
        "platform": "Google Search",
        "check_name": "全体CTR（良好）",
        "severity": "low",
        "failed": False,
        "description": f"全体CTR {overall_ctr*100:.2f}%。ベンチマーク（2%以上）を達成",
        "action": "広告出稿でさらなるクリック数増加を狙う",
        "estimated_impact": "SEO×広告の相乗効果",
    }


def check_sc10_country_traffic(country_data):
    """SC-10: 地域ターゲット外からの流入確認"""
    if not country_data:
        return None

    total_clicks = sum(c["clicks"] for c in country_data)
    if total_clicks == 0:
        return None

    japan_keywords = ["japan", "jp", "日本"]
    japan_clicks = sum(
        c["clicks"] for c in country_data
        if any(kw in c["country"].lower() for kw in japan_keywords)
    )

    non_japan_ratio = (total_clicks - japan_clicks) / total_clicks

    if non_japan_ratio > 0.1:
        return {
            "check_id": "SC-10",
            "platform": "Webサイト",
            "check_name": "海外トラフィックの混入",
            "severity": "medium",
            "failed": True,
            "description": f"日本以外からのクリックが{non_japan_ratio*100:.1f}%。日本語サービスへの海外流入はCVRを下げる要因",
            "action": "Google AdsでJapanのみターゲティング設定を確認",
            "estimated_impact": "実質的なCVR改善",
        }
    return None


def check_sc11_trend(date_data):
    """SC-11: トレンド上昇の検知"""
    if not date_data:
        return None

    headers  = list(date_data[0].keys())
    date_col = find_column(headers, ["日付", "date", "Date"])
    clicks_col = find_column(headers, COLUMN_MAPS["clicks"])

    if not date_col or not clicks_col:
        return None

    monthly = {}
    for row in date_data:
        try:
            d = row.get(date_col, "")
            month = d[:7]
            clicks = int(float(row.get(clicks_col, 0)))
            monthly[month] = monthly.get(month, 0) + clicks
        except (ValueError, TypeError):
            continue

    if len(monthly) < 2:
        return None

    sorted_months = sorted(monthly.keys())
    recent   = monthly[sorted_months[-1]]
    prev_avg = sum(monthly[m] for m in sorted_months[:-1]) / len(sorted_months[:-1])

    if prev_avg > 0 and recent > prev_avg * 1.1:
        growth = ((recent / prev_avg) - 1) * 100
        return {
            "check_id": "SC-11",
            "platform": "Webサイト",
            "check_name": "トラフィックトレンド（上昇中）",
            "severity": "low",
            "failed": False,
            "description": f"直近月のクリック数が過去平均比+{growth:.0f}%増加。上昇トレンドが続いている",
            "action": "上昇トレンドを活かした広告投資の好タイミング",
            "estimated_impact": "SEO×広告の相乗効果",
        }

    return None


def check_sc12_recruit_keywords(query_data):
    """SC-12: 求人KWの流入確認"""
    recruit_signals = ["求人", "採用", "募集", "アルバイト", "パート", "正社員", "転職", "求職"]
    recruit_queries = [r for r in query_data if any(s in r["query"] for s in recruit_signals)]

    if not recruit_queries:
        return None

    total_imp = sum(r["impressions"] for r in recruit_queries)
    return {
        "check_id": "SC-12",
        "platform": "Google Search",
        "check_name": "求人KWの流入（副次的）",
        "severity": "low",
        "failed": False,
        "description": f"求人・採用系クエリから{total_imp}表示。採用強化が必要なら求人広告も検討余地あり",
        "action": "Indeed/求人専用LPの作成、または求人特化コンテンツの強化を検討",
        "estimated_impact": "スタッフ採用コストの削減",
    }


def check_sc13_strong_content(query_data):
    """SC-13: 高表示・高クリックの強コンテンツKW発見"""
    strong_kws = [r for r in query_data if r["impressions"] > 1000 and r["clicks"] > 5]

    if not strong_kws:
        return None

    top_kw    = max(strong_kws, key=lambda x: x["impressions"])
    total_imp = sum(r["impressions"] for r in strong_kws)

    return {
        "check_id": "SC-13",
        "platform": "Google Search",
        "check_name": "強コンテンツKWの広告活用機会",
        "severity": "low",
        "failed": False,
        "description": (
            f"「{top_kw['query']}」は{top_kw['impressions']}表示・CTR {top_kw['ctr']*100:.2f}%の強KW。"
            f"{len(strong_kws)}件の高インプKWがあるがCVに直結していない"
        ),
        "action": "これらKWで問い合わせLPへ誘導する広告を設定",
        "estimated_impact": f"月間潜在リーチ {total_imp}件から問い合わせ獲得",
    }


# ===== スコア計算・集計 =====

def run_all_checks(query_data, page_data, device_data, country_data, date_data, industry, site):
    """全チェックを実行してfindingsリストを返す"""
    findings = []

    results = [
        check_sc01_brand_ranking(query_data, site),
        check_sc02_category_ranking(query_data, industry),
        check_sc03_cv_tracking(),
        check_sc04_low_ctr_pages(page_data),
        check_sc05_mobile_ctr(device_data),
        check_sc06_yahoo_missing(),
        check_sc07_high_imp_zero_click(query_data),
        check_sc08_avg_position(query_data),
        check_sc09_overall_ctr(query_data),
        check_sc10_country_traffic(country_data),
        check_sc11_trend(date_data),
        check_sc12_recruit_keywords(query_data),
        check_sc13_strong_content(query_data),
    ]

    for result in results:
        if result is not None:
            findings.append(result)

    return findings


def calculate_score(findings):
    """findingsからスコアを計算（0-100）"""
    score = 100.0
    for f in findings:
        if f.get("failed"):
            sev = f.get("severity", "medium").lower()
            score -= SEVERITY_WEIGHTS.get(sev, 5)
    return max(0, round(score))


def build_benchmarks(query_data, device_data):
    """ベンチマーク比較テーブルを構築"""
    total_clicks = sum(r["clicks"] for r in query_data)
    total_imp    = sum(r["impressions"] for r in query_data)
    overall_ctr  = total_clicks / total_imp if total_imp > 0 else 0
    weighted_pos = (
        sum(r["position"] * r["impressions"] for r in query_data) / total_imp
        if total_imp > 0 else 0
    )

    benchmarks = {
        "平均CTR（業種目安）": {
            "current": f"{overall_ctr*100:.1f}%",
            "average": "4〜6%",
            "diff": "やや低め" if overall_ctr < 0.04 else "適正範囲",
        },
        "加重平均掲載順位": {
            "current": f"{weighted_pos:.1f}位",
            "average": "1〜10位",
            "diff": "▼大幅改善必要" if weighted_pos > 20 else ("▼要改善" if weighted_pos > 10 else "適正範囲"),
        },
        "月間クリック数（集計期間合計）": {
            "current": f"{total_clicks}件",
            "average": "—",
            "diff": "自然検索のみ",
        },
    }

    if device_data:
        total_dev_clicks = sum(d["clicks"] for d in device_data)
        mobile_data = next((d for d in device_data if "mobile" in d["device"].lower() or "スマートフォン" in d["device"]), None)
        if mobile_data and total_dev_clicks > 0:
            mobile_ratio = mobile_data["clicks"] / total_dev_clicks
            benchmarks["モバイル比率"] = {
                "current": f"{mobile_ratio*100:.1f}%",
                "average": "70〜80%",
                "diff": "適正範囲" if 0.70 <= mobile_ratio <= 0.85 else ("高め" if mobile_ratio > 0.85 else "低め"),
            }

    return benchmarks


# ===== 端末出力 =====

def print_terminal_summary(audit_data, md_path, html_path):
    """CLAUDE.md定義の端末サマリー形式で出力"""
    overall  = audit_data.get("overall_score", 0)
    grade, label, _ = get_grade(overall)
    findings = audit_data.get("findings", [])
    counts   = count_by_severity(findings)
    platforms = audit_data.get("platforms", {})

    print()
    print("═" * 55)
    print(f"  広告健全性スコア: {overall}/100 ({grade}: {label})")
    print("═" * 55)
    print()

    for name, pdata in platforms.items():
        pscore = pdata.get("score", 0)
        pg, pl, _ = get_grade(pscore)
        share = pdata.get("budget_share", 0)
        bar   = make_bar(pscore)
        print(f"  [{name}]")
        print(f"  {pscore}/100 ({pg}: {pl}) {bar}  予算シェア {share:.0f}%")
    print()

    print(f"  Critical: {counts['critical']}件  High: {counts['high']}件  Medium: {counts['medium']}件  Low: {counts['low']}件")
    print()

    quick_wins = sorted(
        [f for f in findings if f.get("severity", "").lower() in ("critical", "high") and f.get("failed")],
        key=lambda x: 0 if x.get("severity", "").lower() == "critical" else 1
    )

    if quick_wins:
        print("  【クイックウィン TOP 3】")
        for i, qw in enumerate(quick_wins[:3], 1):
            sev_str  = qw.get("severity", "Medium").upper()
            platform = qw.get("platform", "")
            name_str = qw.get("check_name", "")
            impact   = qw.get("estimated_impact", "")
            print(f"  {i}. [{sev_str}] {platform}: {name_str}")
            if impact:
                print(f"      → {impact}")
    print()

    print(f"  詳細レポート: {md_path}")
    print(f"               {html_path}")
    print("═" * 55)
    print()


# ===== メイン =====

def main():
    parser = argparse.ArgumentParser(
        description="Google Search Console CSVから広告監査レポートを自動生成",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
例:
  python3 analyze_search_console.py ./sc_exports/
  python3 analyze_search_console.py ./sc_exports/ --client "ポラリス" --output ./reports
        """
    )
    parser.add_argument("csv_dir",          help="Search Console CSVファイルのディレクトリ")
    parser.add_argument("--client",         help="クライアント名（省略時: ドメインから推定）")
    parser.add_argument("--site",           help="サイトドメイン（省略時: URLから抽出）")
    parser.add_argument("--output", default=".", help="レポート出力先ディレクトリ（デフォルト: カレント）")

    args = parser.parse_args()

    csv_dir = Path(args.csv_dir)
    if not csv_dir.is_dir():
        print(f"エラー: ディレクトリが見つかりません: {csv_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"\nCSVを読み込み中: {csv_dir}")
    raw_data = parse_csvs(csv_dir)

    query_data   = normalize_query_data(raw_data["query"])
    page_data    = normalize_page_data(raw_data["page"])
    device_data  = normalize_device_data(raw_data["device"])
    country_data = normalize_country_data(raw_data["country"])
    date_data    = raw_data["date"]

    if not query_data and not page_data:
        print(
            "エラー: CSVデータが見つかりません。\n"
            "クエリ.csv または ページ.csv が必要です。\n"
            "（ファイル名に「クエリ」「query」「ページ」「page」が含まれていることを確認してください）",
            file=sys.stderr
        )
        sys.exit(1)

    print(f"  クエリデータ  : {len(query_data)}件")
    print(f"  ページデータ  : {len(page_data)}件")
    print(f"  デバイスデータ: {len(device_data)}件")
    print(f"  国データ      : {len(country_data)}件")
    print(f"  日付データ    : {len(date_data)}件")

    # サイト・業種・地域の検出
    site, _ = (args.site, None) if args.site else (detect_site(page_data) or detect_site(
        [{"page": r.get("query", "")} for r in query_data[:3]]
    ) or "不明", None)

    industry, industry_key = detect_industry(query_data)
    location = detect_location(query_data)
    client   = args.client or site
    period   = detect_period(date_data)

    print(f"\n検出結果:")
    print(f"  サイト    : {site}")
    print(f"  業種      : {industry}")
    print(f"  地域      : {location}")
    print(f"  分析期間  : {period}")

    # チェック実行
    print("\nチェックを実行中...")
    findings = run_all_checks(query_data, page_data, device_data, country_data, date_data, industry, site)
    print(f"  {len(findings)}件のチェック結果")

    # スコア計算
    score = calculate_score(findings)

    # ベンチマーク構築
    benchmarks = build_benchmarks(query_data, device_data)

    # 監査JSONの構築
    audit_data = {
        "client":       client,
        "site":         site,
        "industry":     industry,
        "location":     location,
        "period":       period,
        "generated_at": datetime.now().strftime("%Y-%m-%d"),
        "data_source":  "Google Search Console",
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

    # JSONを保存
    output_path = Path(args.output)
    output_path.mkdir(parents=True, exist_ok=True)
    timestamp    = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path    = output_path / f"sc-audit-data-{timestamp}.json"
    json_path.write_text(json.dumps(audit_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n監査JSONを保存: {json_path}")

    # レポート生成
    print("レポートを生成中...")
    md_path, html_path = generate_reports(audit_data, args.output)

    # 端末サマリー出力
    print_terminal_summary(audit_data, md_path, html_path)


if __name__ == "__main__":
    main()
