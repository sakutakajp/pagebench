# ステージング179の固定単回実測

基点は登録用main 6f7d2b3bc7f257062de84055b20606a528554b57、専用workflow IDは446474736。起動refは旧署名付き179の未作成refの子で、末尾は候補の完全SHA。Gitのref名衝突により、存在中は旧179ブランチを同時に作れない。子refと永続予約を成否にかかわらず保持する。新規通常pushそのものが唯一のイベントで、別のdispatchや再送はしない。専用workflowの初回run・初回attemptに限定。期限は2026-12-10 00:00 UTC。既存署名付きファイルは測定用checkoutの元のバイト列として復元し、使い捨てcheckout内の入口だけを差し替える。

対象は固定プランの179 /ja/random/ のみ。ステージングブローカ、表示・字形判定、隔離、終了証跡、Chrome 158.0.8127.107、Lighthouse 13.6.0、Node 22.19.0は固定。資格の永続化はオフ。旧Codexが独自に保全した完全SHAと予約を起点に、公式run・job・artifactとZIPの全証跡をreceive179.pyで検証後、従来の別接続で保存・独立読戻しする。

旧Codexで使う手順は、正式headをcontrolにcheckoutし、その隣のworkerを固定親486e670cd799de8487b024dc08eae5886a9d06d2にcheckoutして、workerから次を実行する。実測ワーカーが渡す予約を受け入れない。

```sh
python3 -IB ../control/tools/review179/source.py restore
python3 -IB ../control/tools/review179/receive179.py RUN_ID JOB_ID ARTIFACT_ID official.zip prior-reservation.json verified-row.json
```

起動元はoperator179.py preflight HEAD、次にsend-once HEAD --ledger DIRECTORYを使用する。旧側は起動前に保全した同じpreflight出力・完全SHAを使用する。予約はfsync後、新規ref作成だけを許す通常pushを1回行う。成否不明はresolveの読取りだけに移る。実測jobのGitHub権限は読み取りのみ。公開リポジトリ全体の任意の書込者による別workflowの起動や管理者によるref削除まで制限する機能はない。
