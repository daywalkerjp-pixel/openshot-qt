# Generate Video with PixVerse (OpenShot fork feature)

**Powered by PixVerse.** Generate AI video clips without leaving
OpenShot: pick a model, write a prompt, and the finished clip is
downloaded and added to Project Files automatically.

Models include PixVerse's own (V7, V6, C1) and the third-party
models hosted by PixVerse — Seedance, Kling, Veo and Wan — because
generation runs through the official PixVerse CLI on your own
PixVerse account.

## Setup (one time)

1. Install Node.js 22.12+ (LTS) with the official installer from
   https://nodejs.org/en/download — on Windows use the
   "Windows Installer (.msi)" button, on macOS the ".pkg" button
   near the bottom of the page. The `fnm` / `winget` commands shown
   at the top of that page are an optional developer alternative;
   you do not need to run them. Then install the official PixVerse CLI:

   ```
   npm install -g pixverse
   ```

2. Sign in with your PixVerse account:

   ```
   pixverse auth login
   ```

   This opens a browser sign-in. Generation spends your normal
   PixVerse account credits (Web/CPP credits included) — no separate
   API credit purchase is needed.

3. In OpenShot, open **Generate > Generate with PixVerse...**
   (Ctrl+Shift+G), choose backend **PixVerse CLI (account credits)**.
   If `pixverse` is not on your PATH, enter its full path in the
   **CLI path** field. The dialog checks the program exists and
   tells you what to install if it does not.

## Generating

- **Prompt** — describe the shot: subject, action, camera, lighting.
- **Model / Duration / Aspect / Quality** — duration 3–60 s
  (model limits apply). Cost depends on model, quality and duration;
  check your balance with `pixverse account info`.
- **Project image / Reference image** — optional. Pick an image
  already in Project Files, or browse to any PNG/JPEG/WebP, for
  image-to-video. Leave empty for text-to-video.
- **Generate audio** — model-dependent.
- Press **Generate** and confirm. Progress shows in the dialog;
  **Cancel** stops waiting (a submitted job may still finish and be
  billed by PixVerse). On completion the clip is saved under
  `<OpenShot user folder>/pixverse-output/` and imported into
  Project Files.

Settings (backend, model, duration, aspect, quality, audio, CLI
path) are remembered between sessions. Your API key and prompts are
never stored.

## Other backends

- **Mock** — default. No network, no credits; imports a local sample
  clip. For trying the dialog safely.
- **Developer API key** — uses platform.pixverse.ai API credits,
  which are a **separate pool** from Web/CPP credits, and only
  PixVerse's own models. The CLI backend is recommended for most
  users.

## Troubleshooting

- *"PixVerse CLI not found"* — install the CLI (above) or set the
  full path in **CLI path**.
- *Auth error / exit code 3* — run `pixverse auth login` again.
- *Insufficient credits / exit code 4* — check
  `pixverse account info`; top up on pixverse.ai.
- *Generation failed / exit code 5* — the model may reject the
  duration/quality/reference combination; adjust and retry.

## Notes

PixVerse is a trademark of its owner. The PixVerse logo is the
official file from https://pixverse.ai/en/brand, used unmodified.
This OpenShot fork is not affiliated with or endorsed by PixVerse.
Generated content is subject to PixVerse's terms; label AI-generated
content where the publishing platform requires it.

---

# PixVerseで動画生成（OpenShotフォーク機能）

**Powered by PixVerse。** OpenShotから離れずにAI動画を生成できます。
モデルを選んでプロンプトを書くと、完成したクリップがダウンロード
され、Project Filesへ自動で追加されます。

PixVerse独自モデル（V7、V6、C1）に加え、PixVerseがホストする
サードパーティーモデル（Seedance、Kling、Veo、Wan）も使えます。
生成は公式PixVerse CLI経由で、ご自身のPixVerseアカウントで実行
されるためです。

## 初期設定（1回だけ）

1. Node.js 22.12以上（LTS）を公式インストーラーで入れる:
   https://nodejs.org/ja/download の下の方にある緑のボタン
   （Windowsは「Windows インストーラー (.msi)」、Macは「.pkg」）を
   使ってください。ページ上部の `fnm` / `winget` コマンド例は
   開発者向けの別方式で、実行不要です。そのうえで公式PixVerse CLIをインストール:

   ```
   npm install -g pixverse
   ```

2. PixVerseアカウントでサインイン:

   ```
   pixverse auth login
   ```

   生成には通常のPixVerseアカウントクレジット（Web／CPPクレジット
   含む）が使われます。APIクレジットの別途購入は不要です。

3. OpenShotで **Generate > Generate with PixVerse...**
   （Ctrl+Shift+G）を開き、バックエンドに
   **PixVerse CLI (account credits)** を選択。`pixverse` がPATHに
   無い場合は **CLI path** にフルパスを入力してください。ダイアログが
   プログラムの有無を確認し、無ければ導入方法を表示します。

## 生成の流れ

- **Prompt** — 被写体、動作、カメラ、照明を記述。
- **Model / Duration / Aspect / Quality** — 尺は3〜60秒（モデル上限
  あり）。コストはモデル・画質・尺で変わります。残高は
  `pixverse account info` で確認できます。
- **Project image / Reference image** — 任意。Project Files内の画像
  を選ぶか、PNG/JPEG/WebPを指定すると画像から動画生成になります。
  空欄ならテキストから生成。
- **Generate** を押して確認すると生成が始まります。完了すると
  `<OpenShotユーザーフォルダ>/pixverse-output/` に保存され、
  Project Filesへ取り込まれます。**Cancel** は待機を止めますが、
  送信済みジョブはPixVerse側で完了・課金される場合があります。

設定（バックエンド、モデル、尺、アスペクト比、画質、音声、CLI
パス）は次回起動時も保持されます。APIキーとプロンプトは保存され
ません。

## トラブルシューティング

- 「PixVerse CLI not found」— CLIをインストールするか、**CLI path**
  にフルパスを設定。
- 認証エラー（終了コード3）— `pixverse auth login` を再実行。
- クレジット不足（終了コード4）— `pixverse account info` で残高を
  確認し、pixverse.aiで補充。
- 生成失敗（終了コード5）— 尺・画質・参照画像の組み合わせをモデル
  が受け付けない場合があります。調整して再試行してください。

## 注意

PixVerseは各権利者の商標です。ロゴは公式ブランドページ
https://pixverse.ai/en/brand のファイルを無改変で使用しています。
本フォークはPixVerseと提携・推奨関係にありません。生成物は
PixVerseの規約に従い、投稿先プラットフォームが求める場合は
AI生成コンテンツの表示を行ってください。
