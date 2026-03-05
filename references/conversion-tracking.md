# コンバージョン計測実装ガイド

## 1. Google Ads + GA4 連携

### 基本構成
```
ユーザー行動
    ↓
GA4（Googleタグ経由でイベント収集）
    ↓
Google Ads にインポート（推奨）
または
Google Ads タグで直接計測（補完）
```

### GA4 推奨設定

**eコマース設定（EC向け）**
```javascript
// GA4 購入イベント（GTM経由推奨）
gtag('event', 'purchase', {
  transaction_id: 'T_12345',
  value: 10000,
  currency: 'JPY',
  items: [{
    item_id: 'PROD_001',
    item_name: '商品名',
    price: 10000,
    quantity: 1
  }]
});
```

**リード計測（BtoB・サービス業向け）**
```javascript
gtag('event', 'generate_lead', {
  value: 5000,  // リードの想定価値（任意）
  currency: 'JPY'
});
```

### 拡張コンバージョン（Google Ads）
- **目的**: ハッシュ化された顧客データ（メール・電話）でCV計測精度を向上
- **実装方法**: GTMまたは直接タグ実装
- **効果**: iOS/Cookie制限環境下でのCV補完（10〜30%向上）

### GA4 → Google Ads インポート設定手順
1. Google Ads管理画面 → ツール → コンバージョン
2. 「新しいコンバージョンアクション」→「Googleアナリティクス（GA4）」
3. インポートするGA4イベントを選択
4. アトリビューションモデルを選択（データドリブン推奨）

---

## 2. Yahoo!広告タグ

### タグ構成
```html
<!-- サイトジェネラルタグ（全ページに設置） -->
<script>
(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'yw-tag.js start': new Date().getTime(),event:'yw-tag.js'});
var f=d.getElementsByTagName(s)[0],j=d.createElement(s),dl=l!='yw_datalayer'?'&l='+l:'';
j.async=true;j.src='https://s.yimg.jp/images/listing/tool/cv/ytag.js';
f.parentNode.insertBefore(j,f);
})(window,document,'script','yw_datalayer','YSS-XXXXX');
</script>

<!-- コンバージョン測定タグ（CVページに設置） -->
<script>
yw_datalayer.push({
  'yw-tag': 'conversion',
  'yw-tag-id': 'YSS-XXXXX',
  'yw-conversion-id': 'CONV_ID',
  'yw-value': 10000  // コンバージョン値（任意）
});
</script>
```

### 注意点
- `YSS-XXXXX` は自身のYahoo!広告タグIDに変更
- GTM経由での設置も可能（Yahoo!広告タグテンプレート使用）
- サイトジェネラルタグとコンバージョンタグは必ず分離して設置

---

## 3. Meta ピクセル + Conversions API

### ピクセル実装（クライアントサイド）
```javascript
<!-- Meta Pixel コード -->
!function(f,b,e,v,n,t,s){...}(window, document,'script',
'https://connect.facebook.net/en_US/fbevents.js');
fbq('init', 'PIXEL_ID');
fbq('track', 'PageView');

// 購入イベント
fbq('track', 'Purchase', {
  value: 10000,
  currency: 'JPY',
  content_ids: ['PROD_001'],
  content_type: 'product'
});
```

### Conversions API（サーバーサイド）
```python
# Python例（Conversions API SDK使用）
from facebook_business.adobjects.serverside.event import Event
from facebook_business.adobjects.serverside.event_request import EventRequest

event = Event(
    event_name='Purchase',
    event_time=int(time.time()),
    event_id='unique_event_id_123',  # 重複排除用
    user_data=UserData(
        email_address=hashlib.sha256('user@example.com'.encode()).hexdigest(),
    ),
    custom_data=CustomData(value=10000, currency='JPY')
)
event_request = EventRequest(pixel_id='PIXEL_ID', events=[event])
event_request.execute()
```

### 重複排除の実装
- ピクセルとCAPI両方で **同一の `event_id`** を使用すること
- `event_id`: UUID または注文IDを使用
- Meta のイベントマネージャーで「重複排除」が設定されていることを確認

---

## 4. LINE Tag

### 実装コード
```html
<!-- LINE Tag（全ページ） -->
<script>
(function(g,d,o){g._ltq=g._ltq||[];g._lt=g._lt||function(){g._ltq.push(arguments)};
var h=location.protocol==='https:'?'https://d.line-scdn.net':'http://d.line-scdn.net';
var s=d.createElement('script');s.async=1;
s.src=h+'/n/line_tag/public/release/v1/lt.min.js';
var t=d.getElementsByTagName('script')[0];t.parentNode.insertBefore(s,t);
})(window, document, 'script');
_lt('init', {customerType: 'lap', tagId: 'TAG_ID'});
_lt('send', 'pv', ['TAG_ID']);
</script>

<!-- コンバージョンタグ（CVページ） -->
<script>
_lt('send', 'cv', {type: 'Conversion'}, ['TAG_ID']);
</script>
```

---

## 5. TikTok Pixel + Events API

### ピクセル実装
```javascript
// TikTok Pixel
!function (w, d, t) {
  w.TiktokAnalyticsObject=t;
  var ttq=w[t]=w[t]||[];
  // ...
}(window, document, 'ttq');

ttq.load('PIXEL_ID');
ttq.page();

// 購入イベント
ttq.track('PlaceAnOrder', {
  content_id: ['PROD_001'],
  value: 10000,
  currency: 'JPY'
});
```

---

## 6. LinkedIn Insight Tag

```html
<!-- Insight Tag（全ページ） -->
<script type="text/javascript">
_linkedin_partner_id = "PARTNER_ID";
window._linkedin_data_partner_ids = window._linkedin_data_partner_ids || [];
window._linkedin_data_partner_ids.push(_linkedin_partner_id);
</script>
<script type="text/javascript">
(function(l) {
if (!l){window.lintrk = function(a,b){window.lintrk.q.push([a,b])};
window.lintrk.q=[]}
var s = document.getElementsByTagName("script")[0];
var b = document.createElement("script");
b.type = "text/javascript";b.async = true;
b.src = "https://snap.licdn.com/li.lms-analytics/insight.min.js";
s.parentNode.insertBefore(b, s);})(window.lintrk);
</script>

<!-- コンバージョントラッキング（CVページ） -->
<script>
lintrk('track', { conversion_id: CONVERSION_ID });
</script>
```

---

## 7. Microsoft UET Tag

```javascript
// UETタグ（全ページ）
(function(w,d,t,r,u){
  w[u]=w[u]||function(){(w[u].q=w[u].q||[]).push(arguments)};
  t=d.createElement(t);t.async=!0;t.src=r;
  r=d.getElementsByTagName(t)[0];r.parentNode.insertBefore(t,r);
})(window,document,'script','//bat.bing.com/bat.js','uetq');
uetq = window.uetq || [];
uetq.push('event', '', {'revenue_value': '', 'currency': 'JPY'});
```

---

## 8. X Pixel

```javascript
// Xユニバーサルウェブサイトタグ
!function(e,t,n,s,u,a){e.twq||(s=e.twq=function(){s.exe?s.exe.apply(s,arguments):s.queue.push(arguments);
},s.version='1.1',s.queue=[],u=t.createElement(n),u.async=!0,u.src='https://static.ads-twitter.com/uwt.js',
a=t.getElementsByTagName(n)[0],a.parentNode.insertBefore(u,a))}(window,document,'script');
twq('config','PIXEL_ID');

// CVイベント
twq('event', 'tw-PIXEL_ID-EVENT_ID', {
  value: 10000,
  currency: 'JPY',
  conversion_id: 'unique_id'
});
```

---

## 9. クロスプラットフォーム計測の注意事項

### 重複コンバージョンの防止

**問題**: 複数プラットフォームが同一ユーザーのCVを二重・三重にカウントする

**解決策**:
1. **GA4をマスターとする**: 全CVはGA4で一元管理し、各広告プラットフォームへインポート
2. **GTM（Google Tag Manager）での一元管理**: 全タグをGTMで管理することで重複リスクを低減
3. **アトリビューションツールの検討**: Northbeam、Triplewhale等の外部ツール（大規模向け）

### アトリビューションウィンドウの統一推奨

| プラットフォーム | デフォルト設定 | 推奨設定 |
|---|---|---|
| Google Ads | クリック30日/ビュー1日 | クリック30日（業種に応じて） |
| Meta Ads | クリック7日/ビュー1日 | クリック7日/ビュー1日 |
| Yahoo!広告 | 検索30日/ディスプレイ7日 | デフォルトで基本OK |
| LINE広告 | クリック7日 | デフォルトで基本OK |
| TikTok Ads | クリック7日/ビュー1日 | クリック7日 |

### GTMでの一元管理推奨構成

```
GTM Container
├── Google Tag（GA4 + Google Ads）
├── Yahoo!タグ
├── Meta Pixel
├── LINE Tag
├── TikTok Pixel
├── LinkedIn Insight Tag
├── Microsoft UET
└── X Pixel

各タグのトリガー:
- All Pages → ベースタグ
- CV完了ページ → コンバージョンタグ
- 購入完了 → eコマースタグ（データレイヤー連携）
```

### サーバーサイドタグ（sGTM）の推奨
- **Chrome/Safari のサードパーティCookie制限への対応**
- Meta CAPI、TikTok Events APIはサーバーサイドから送信
- Google Cloud Run または Stape.io での実装が一般的
