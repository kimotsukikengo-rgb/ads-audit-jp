# 有料広告監査・最適化ツール（Ads Audit JP）

## スキル概要

日本市場特化の包括的な有料広告監査・最適化スキル。
Google Ads、Meta Ads、Yahoo!広告、LINE広告、TikTok Ads、LinkedIn Ads、Microsoft Ads、X(Twitter)広告の8プラットフォーム・186項目の自動チェック、重み付けスコアリング（0-100）、並列エージェント処理、業界別テンプレートに対応。

## トリガー条件

以下のキーワード・場面でこのスキルを使用すること：
- 広告監査、広告最適化、広告運用チェック、広告アカウント診断
- 広告パフォーマンス分析、コンバージョン計測チェック
- 広告費の無駄遣い発見、CPA/ROAS改善、入札戦略の見直し
- リスティング広告の改善、SNS広告の監査、ディスプレイ広告の最適化
- 動画広告の監査、リマーケティング設定の確認
- キーワード：「広告」「ads」「運用」「監査」「audit」「最適化」「CPA」「ROAS」「コンバージョン」

## コマンド体系

```
/ads audit          — 全プラットフォーム並列監査（メインコマンド）
/ads google         — Google Ads 深掘り分析（検索・PMax・YouTube・デマンドジェネ）
/ads meta           — Meta Ads 深掘り分析（Facebook・Instagram・Advantage+）
/ads yahoo          — Yahoo!広告 深掘り分析（検索・ディスプレイ）
/ads line           — LINE広告 深掘り分析（LAP・Talk Head View）
/ads tiktok         — TikTok Ads 深掘り分析（クリエイティブ・Smart+）
/ads linkedin       — LinkedIn Ads 深掘り分析（B2B・リードジェン）
/ads microsoft      — Microsoft Ads 深掘り分析（Bing・Copilot統合）
/ads x              — X(Twitter)広告 深掘り分析
/ads budget         — 全体予算配分・入札戦略レビュー
/ads creative       — クロスプラットフォーム クリエイティブ監査
/ads landing        — ランディングページ品質監査
/ads plan <業種>    — 業界テンプレート付き戦略プラン提案
/ads competitor     — 競合広告インテリジェンス
/ads report         — 監査レポートファイル生成（Markdown + HTML）
```

## 監査実行フロー

### `/ads audit` 実行時の処理

1. **データ収集**: ユーザーから広告アカウントのエクスポートデータ、スクリーンショット、API出力などを受け取る
2. **ビジネスタイプ検出**: アカウントシグナルから業種を自動識別
3. **アクティブプラットフォーム特定**: データから使用中のプラットフォームを検出
4. **並列サブエージェント起動**: 最大8エージェントを同時実行（Agent ツールを使用）
5. **結果統合**: プラットフォーム別スコアを予算シェアで重み付け統合
6. **アクションプラン生成**: 優先度付きのクイックウィン提案
7. **レポート出力**: ターミナル表示 + Markdown/HTMLファイル生成

### 並列サブエージェント構成

`/ads audit` 実行時、以下のサブエージェントを Agent ツール（subagent_type: "general-purpose"）で並列起動する：

| エージェント | 担当 | チェック数 | リファレンス |
|---|---|---|---|
| audit-google | Google Ads | G01-G48: 48項目 | `references/google-audit.md` |
| audit-meta | Meta Ads | M01-M30: 30項目 | `references/meta-audit.md` |
| audit-yahoo | Yahoo!広告 | Y01-Y28: 28項目 | `references/yahoo-audit.md` |
| audit-line | LINE広告 | L01-L20: 20項目 | `references/line-audit.md` |
| audit-tiktok | TikTok Ads | T01-T18: 18項目 | `references/tiktok-audit.md` |
| audit-linkedin | LinkedIn Ads | LI01-LI14: 14項目 | `references/linkedin-audit.md` |
| audit-microsoft | Microsoft Ads | MS01-MS14: 14項目 | `references/microsoft-audit.md` |
| audit-x | X広告 | X01-X14: 14項目 | `references/x-audit.md` |

各サブエージェントの起動時プロンプトに含める情報：
- 当該プラットフォームのチェックリスト（references/ から読み込み）
- ユーザー提供データの該当部分
- 業種検出結果（該当するベンチマーク参照用）
- スコアリングルール（`references/scoring-system.md`）

## スコアリングシステム

詳細は `references/scoring-system.md` を参照。要点：

### 広告健全性スコア（0-100）

| 重要度 | 重み | 意味 |
|---|---|---|
| Critical | ×3.0 | 売上・データ喪失リスク。即時対応必須 |
| High | ×2.0 | 顕著なパフォーマンス低下。7日以内に対応 |
| Medium | ×1.0 | 最適化の余地あり。30日以内に対応 |
| Low | ×0.5 | ベストプラクティス推奨。バックログ |

### 全体スコア算出

```
Platform_Score = 100 - Σ(failed_check_severity_weight × deduction_points)
Overall_Score = Σ(Platform_Score × Platform_Budget_Share)
```

### グレード

| グレード | スコア | 状態 |
|---|---|---|
| A | 90-100 | 優秀 |
| B | 75-89 | 良好 |
| C | 60-74 | 要注意 |
| D | 40-59 | 問題多数 |
| F | 0-39 | 緊急 |

## クオリティゲート（ハードルール）

以下は例外なく適用される絶対ルール。違反発見時はスコアに関係なくCriticalとして報告：

- **3倍キルルール**: CPA が目標の3倍を超えるキャンペーンは即時停止を推奨
- **ブロードマッチ単独禁止**: スマート入札なしでのブロードマッチ使用は禁止
- **コンバージョン重複検知**: 同一コンバージョンの二重計測を発見したら最優先で報告
- **学習期間保護**: 自動入札の学習フェーズ中（通常7日間）の設定変更は非推奨
- **予算不足閾値**: 日予算の消化率が95%以上で制限がかかっている場合は警告
- **特別広告カテゴリ遵守**: 医療・金融・人材など規制業界の広告ポリシー違反チェック
- **Yahoo!広告固有**: 審査NGパターン（薬機法・景表法関連）の事前チェック

## レポート出力形式

### ターミナル出力（サマリー）

```
═══════════════════════════════════════════════
  広告健全性スコア: XX/100 (グレード)
═══════════════════════════════════════════════

  [各プラットフォーム]: XX/100 (グレード) ████████░░ 予算シェア XX%

  Critical: X件  High: X件  Medium: X件  Low: X件

  【クイックウィン TOP 3】
  1. [重要度] プラットフォーム: 内容 → 改善見込み
  ...

  詳細レポート: ./ads-audit-report.html
═══════════════════════════════════════════════
```

### レポートファイル（Markdown + HTML）

`scripts/generate_report.py` を使用して生成。内容：
- エグゼクティブサマリー（経営層向け1ページ）
- プラットフォーム別詳細スコアと問題一覧
- 優先度別アクションプラン（担当者・期限目安付き）
- 業界ベンチマークとの比較
- 改善による推定効果

## リファレンスファイル（オンデマンド読み込み）

起動時負荷を最小化するため、全ファイルを一括読み込みしないこと。必要なファイルのみ読み込む。

| ファイル | 読み込みタイミング |
|---|---|
| `references/scoring-system.md` | 常時（全監査で参照） |
| `references/google-audit.md` | `/ads audit` `/ads google` |
| `references/meta-audit.md` | `/ads audit` `/ads meta` |
| `references/yahoo-audit.md` | `/ads audit` `/ads yahoo` |
| `references/line-audit.md` | `/ads audit` `/ads line` |
| `references/tiktok-audit.md` | `/ads audit` `/ads tiktok` |
| `references/linkedin-audit.md` | `/ads audit` `/ads linkedin` |
| `references/microsoft-audit.md` | `/ads audit` `/ads microsoft` |
| `references/x-audit.md` | `/ads audit` `/ads x` |
| `references/benchmarks-jp.md` | 業種検出後 |
| `references/bidding-strategies.md` | `/ads budget` |
| `references/budget-allocation.md` | `/ads budget` `/ads plan` |
| `references/industry-templates.md` | `/ads plan` |
| `references/compliance-jp.md` | コンプライアンスチェック時 |
| `references/conversion-tracking.md` | トラッキング監査時 |
| `references/creative-specs.md` | `/ads creative` |

## 業種自動検出

| 業種 | 検出シグナル |
|---|---|
| SaaS/IT | トライアル開始イベント、デモリクエスト、長い帰属ウィンドウ |
| EC/通販 | 購入イベント、商品フィード、Shopping/PMax |
| 地域サービス | 電話拡張、位置情報ターゲティング、来店イベント |
| B2B企業 | LinkedIn Ads使用、ABMリスト、高CPA許容 |
| 不動産 | 物件フィード、エリア集中型ターゲティング |
| 人材・求人 | 応募イベント、Indeed/求人ボックス連携 |
| 医療・クリニック | 来院予約イベント、地域密着、薬機法対象 |
| 教育・スクール | 資料請求・無料体験イベント、季節変動パターン |
| 金融・保険 | 見積もりイベント、厳格なコンプライアンス要件 |
| D2C/サブスク | 初回購入・定期購入イベント、LTV重視指標 |

## 日本市場固有の考慮事項

1. **Yahoo!広告**: 日本で検索シェア約15-20%。Google Adsとは異なる審査基準・入稿規定
2. **LINE広告**: 日本国内MAU 9,700万人。独自のターゲティング・配信面
3. **規制対応**: 薬機法、景品表示法、特定商取引法、金融商品取引法
4. **商習慣**: 日本語クリエイティブの文字数制限、季節イベント（お中元・お歳暮・GW等）
5. **X(Twitter)広告**: 日本はX利用率が世界的に高い
6. **ベンチマーク**: CPC・CTR・CVRは日本市場固有の基準値を使用
