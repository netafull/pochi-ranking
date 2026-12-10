# pochi-ranking

ポチシリーズ（静的サイト群）向けの「アクセスランキング集計係」です。
GA4 の直近7日で、よく見られたページの順位だけを JSON で返します。

## 目的

各ポチは毎朝 GitHub Actions でページを書き出します。そのビルド時にこのサービスの JSON を1回 GET すれば、
「よく見られているページ」を載せられます。GA4 を読む権限はこのサービスのサービスアカウント1つにまとめ、
各リポジトリには鍵を置きません。認証は Application Default Credentials のみです。

**表示回数は外に出しません。** 返すのは順位とパスだけです。

## エンドポイント

- `GET /ranking/<key>.json` 順位の JSON。未知のキーは 404、GA4 の取得に失敗したら 503（本文に詳細は出さず、ログにだけ出す）
- `GET /healthz` `ok`

```json
{
  "version": 1,
  "site": "conbini",
  "generated_at": "2026-12-09T10:00:00+09:00",
  "period": {"start": "2026-12-02", "end": "2026-12-08"},
  "items": [
    {"rank": 1, "path": "/items/seven-050597.html"},
    {"rank": 2, "path": "/items/lawson-123456.html"}
  ]
}
```

- `period` は JST の7日前から昨日まで
- パスはクエリ・`#`・末尾スラッシュを落とし、`.html` が無ければ補ってから合算します。同数はパスの昇順
- 上位 `size` 件（初期は20）
- `Cache-Control: public, max-age=3600`
- 結果はサイトごとにメモリへ保持し、JST の日付が変わるまで再利用します（`max-instances=1` 前提）。失敗はキャッシュしません

## サイトの足し方

1. `sites.json` に1件足す（`property_id` は数値のGA4プロパティID。`G-XXXX` ではない）

   ```json
   "キー": {"property_id": "123456789", "path_regex": "^/items/[^/?#]+(\\.html)?(/|[?#].*)?$", "size": 20}
   ```

   `path_regex` は GA4 の `FULL_REGEXP`（RE2）で、個別アイテムページだけに合わせます。一覧・カテゴリ・トップは除外します
2. そのGA4プロパティに、サービスアカウント `pochi-ranking@manga-rss.iam.gserviceaccount.com` を「閲覧者」で追加
3. 再デプロイ

現在の `path_regex` は conbini・fastfood・cafe・sushi・cupmen・famires とも `/items/<チェーン>-<id>.html` の形に合わせています。

## デプロイ（オーナーの確認後に実行）

```
# API の有効化（初回のみ）
zsh -ic 'gcloud services enable analyticsdata.googleapis.com --project manga-rss'

zsh -ic 'cd <clone> && gcloud run deploy pochi-ranking --project manga-rss --region asia-northeast1 --source . --service-account pochi-ranking@manga-rss.iam.gserviceaccount.com --allow-unauthenticated --max-instances=1 --min-instances=0 --memory=256Mi --quiet'
```

## テスト

```
python3 -m unittest
```

GA4 クライアントは注入式で、ライブラリが無くても走ります。Flask が入っていれば HTTP 層のテストも走ります。

## 運用

失敗（503 など）のときは、各ポチが前回の値を使うか、ランキングを非表示にして続行します。ビルドを止めないでください。
