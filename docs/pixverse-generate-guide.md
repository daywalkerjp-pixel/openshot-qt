# PixVerse Generate — How-to & Tips

**Powered by PixVerse.** This guide covers the "Generate with
PixVerse" add-on dialog in this OpenShot fork: setup, everyday use,
prompt and model tips, credit-saving habits, and troubleshooting.
For the short version see `pixverse-generate-README.md`.

---

## 1. What it does

Open **Generate > Generate with PixVerse...** (Ctrl+Shift+G), write a
prompt, pick a model, and press **Generate**. The clip is generated
on your PixVerse account through the official PixVerse CLI,
downloaded to `<OpenShot user folder>/pixverse-output/`, and added
to **Project Files** automatically — ready to drag onto the timeline.

Because generation goes through PixVerse, you can use PixVerse's own
models (V7, V6, C1) **and** the third-party models PixVerse hosts:
Seedance, Kling, Veo and Wan. One account, one credit balance.

## 2. Setup (one time)

Requirements: a PixVerse account with credits, and Node.js 22.12+.
Install Node.js with the official installer (.msi on Windows, .pkg on
macOS) from https://nodejs.org/en/download — the `fnm` commands at the
top of that page are optional and not required.

```
npm install -g pixverse
pixverse auth login
```

`auth login` opens a browser sign-in (OAuth device flow). Your
password never passes through OpenShot; the CLI keeps its own
session. Generation spends your **normal PixVerse account credits**
(Web/CPP credits included). No API key and no separate API credit
purchase are needed.

In the dialog, choose backend **PixVerse CLI (account credits)**.
If `pixverse` is not on your PATH, type its full path in **CLI
path** (on Windows the npm shim `pixverse.cmd` is handled
automatically). The dialog checks the program exists and shows
install/login guidance when it does not.

## 3. The dialog, field by field

| Field | Notes |
|---|---|
| Prompt | Describe subject, action, camera, lighting (see §5). |
| Model | See §4 for picking. |
| Duration (s) | 3–60, model limits apply. Start short (§6). |
| Aspect | Choices follow the selected model. Match your project profile. |
| Quality | Choices follow the selected model. Higher costs more; 720p is a good draft default where available. |
| Project image | Pick an image already in Project Files as the reference (image-to-video). |
| Reference image | Or browse to any PNG/JPEG/WebP file. Empty = text-to-video. |
| Generate audio | Model-dependent; some models ignore or reject it. |
| Backend | Mock (safe trial), PixVerse CLI (recommended), Developer API key (separate credit pool, PixVerse models only). |
| CLI path / API key | Only the field for the selected backend is enabled. |

Settings (backend, model, duration, aspect, quality, audio, CLI
path) are remembered. Prompts and API keys are never stored.

Pressing **Generate** asks for confirmation first, because real
backends spend credits. Progress and status show in the dialog.
**Cancel** stops waiting locally; a job already submitted may still
finish on PixVerse and be billed. When generation completes, the
status line shows `Imported: <file>` and the clip appears in Project
Files with a thumbnail.

## 4. Picking a model

- **seedance-2.0-fast** — fast, good motion, our verified default
  for drafts (measured: 5 s / 720p = 135 account credits).
- **seedance-2.0-standard / 2.5** — higher quality, slower/pricier.
- **pixverse-v7** — PixVerse's flagship; strong for longer takes and
  dialogue-style shots. Note V7's own pricing differs from
  third-party models.
- **kling-3.0-pro / kling-o3-pro / kling-4.0** — strong character
  motion and physics.
- **veo-3.1-fast / lite / standard** — photorealism and audio.
- **wan-3.0** — stylized/anime-leaning work.
- **v6 / pixverse-c1** — cheaper PixVerse options for tests.

Exact prices live in your account and change over time; the dialog
deliberately does not invent a number for the CLI backend. Check
with `pixverse account info` before and after a session if you are
budgeting tightly.

## 5. Prompt tips

- **One shot, one idea.** Subject + action + camera + light:
  *"Snowy neon street at dusk, gentle snowfall, warm shop lights,
  slow dolly forward, cinematic."*
- **Give the camera a verb.** "Slow dolly forward", "orbit left",
  "static tripod", "handheld follow" beat no camera direction.
- **Describe motion, not just the scene.** "Waves crash against the
  pier" animates; "a pier" may sit still.
- **Keep text out of the frame** unless the model is known for it;
  signs and logos often melt. Add titles later in OpenShot.
- **Reference image = first-frame anchor.** The model animates from
  your image, so composition, character and palette carry over.
  Prompt then describes *what moves*, not what the scene is.
- **Match aspect to the reference.** A 16:9 reference into a 9:16
  generation forces a crop/recompose and can distort subjects.
- Reference files: PNG/JPEG/WebP, up to 4096×4096 / 20 MB (the CLI
  compresses). A clean, sharp, well-lit reference beats an upscaled
  blurry one.

## 6. Credit-saving workflow

1. **Draft at 5 s / 720p** with a fast model. Judge motion and
   composition, not final sharpness.
2. **Iterate on the prompt**, not the duration. One variable at a
   time tells you what fixed it.
3. **Lock the shot, then spend**: regenerate the keeper at higher
   quality/duration, or upscale the approved clip in PixVerse.
4. **Generate variations deliberately.** Each Generate is a new paid
   job; there is no free re-roll. Keep prompts in a text file next
   to the project so a good setup is reproducible.
5. Watch the balance: `pixverse account info`. Daily credits are
   spent before bonus/membership credits.

## 7. Editing workflow tips

- Generated clips land in Project Files like any import: trim,
  speed-ramp, add transitions, titles (Animated Title), and audio
  on the timeline as usual.
- For a sequence, generate **several short shots** (5–10 s) rather
  than one long take: cheaper to fix one bad shot, and cuts hide
  model drift. Use the last frame of one clip as the reference
  image of the next for continuity (export a frame, add it to
  Project Files, pick it in **Project image**).
- Keep the project profile's aspect/resolution equal to your
  generation settings to avoid scaling surprises on export.
- File names are `pixverse-<model>-<date>-<time>.mp4` in the
  `pixverse-output` folder; rename in Project Files if you like —
  the file on disk keeps its name.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| "PixVerse CLI not found" | `npm install -g pixverse`, or set the full path in **CLI path**. On Windows, reopen OpenShot after installing so PATH refreshes. |
| Auth error (CLI exit 3) | Run `pixverse auth login` again; sessions expire (~30 days). |
| Insufficient credits (exit 4) | `pixverse account info`; top up at pixverse.ai. Remember Web/CPP credits work via CLI, API credits do not. |
| Generation failed (exit 5) | The model rejected the combination (duration/quality/reference/audio). Shorten, lower quality, or drop audio and retry. |
| Input error (exit 6) | Check the reference file exists and is PNG/JPEG/WebP within size limits. Behind a strict proxy/firewall, reference *uploads* can fail with TLS errors while text-to-video still works — try another network, or use an image already in your PixVerse account. |
| Timeout (exit 7 / dialog timeout) | Long/high-quality jobs can outlast the wait. The job may still complete in your PixVerse account; check pixverse.ai before re-generating (avoid double billing). |
| Clip imported but black in preview | Usually a preview-cache hiccup; move the playhead or re-add the clip. The file itself is standard H.264/yuv420p. |

## 9. Limitations (prototype)

- One reference image; no reference video/audio, multi-shot, seed,
  or negative-prompt controls yet (the CLI supports more than the
  dialog exposes).
- No in-dialog balance or exact price quote for the CLI backend.
- Cancel does not cancel the server-side job or refund credits.
- Developer-API backend is a skeleton: separate API credits,
  PixVerse models only, key kept in memory only.

## 10. Credits & trademarks

PixVerse is a trademark of its owner. The logo in the dialog is the
official file from https://pixverse.ai/en/brand, used unmodified.
This fork is not affiliated with or endorsed by PixVerse. Generated
content is subject to PixVerse's terms; label AI-generated content
where the publishing platform requires it.

---

# PixVerse Generate — 使い方とTips

**Powered by PixVerse。** このOpenShotフォークの「Generate with
PixVerse」ダイアログの使い方、プロンプトとモデル選びのコツ、
クレジットを無駄にしない運用、トラブルシューティングをまとめた
ガイドです。短い版は `pixverse-generate-README.md` を参照。

## 1. できること

**Generate > Generate with PixVerse...**（Ctrl+Shift+G）を開き、
プロンプトを書いてモデルを選び **Generate** を押すだけです。
生成は公式PixVerse CLI経由でご自身のアカウントで実行され、
完成クリップは `<OpenShotユーザーフォルダ>/pixverse-output/` に
ダウンロードされて **Project Files** へ自動追加されます。
タイムラインへドラッグするだけです。

PixVerse経由のため、独自モデル（V7、V6、C1）に加えて
サードパーティーモデル（Seedance、Kling、Veo、Wan）も同じ
アカウント・同じクレジット残高で使えます。

## 2. 初期設定（1回だけ）

必要なもの：クレジットのあるPixVerseアカウント、Node.js 22.12以上。
Node.jsは https://nodejs.org/ja/download 下部の公式インストーラー
（Windowsは .msi、Macは .pkg）で入れてください。ページ上部の
`fnm` コマンド例は任意で、実行不要です。

```
npm install -g pixverse
pixverse auth login
```

`auth login` はブラウザサインイン（OAuthデバイスフロー）です。
パスワードがOpenShotを通ることはなく、セッションはCLI側で保持
されます。生成には**通常のアカウントクレジット**（Web／CPP
クレジット含む）が使われ、APIキーやAPIクレジットの別購入は
不要です。

ダイアログでバックエンド **PixVerse CLI (account credits)** を
選択。`pixverse` がPATHに無ければ **CLI path** にフルパスを入力
（Windowsのnpmシム `pixverse.cmd` は自動処理されます）。
ダイアログがプログラムの有無を確認し、無ければ導入手順を表示
します。

## 3. ダイアログの各項目

| 項目 | 説明 |
|---|---|
| Prompt | 被写体・動作・カメラ・照明を記述（§5）。 |
| Model | 選び方は§4。 |
| Duration (s) | 3〜60秒、モデル上限あり。まず短く（§6）。 |
| Aspect | 選択肢はモデルごとに切り替わる。プロジェクト設定に合わせる。 |
| Quality | 選択肢はモデルごとに切り替わる。高いほど高コスト。下書きは720pが目安（選べるモデルで）。 |
| Project image | Project Files内の画像を参照画像に選べる（画像→動画）。 |
| Reference image | PNG/JPEG/WebPを直接指定。空欄ならテキスト→動画。 |
| Generate audio | モデル依存。無効・拒否されるモデルもある。 |
| Backend | Mock（安全な試用）、PixVerse CLI（推奨）、Developer API key（別勘定クレジット、PixVerseモデル専用）。 |
| CLI path / API key | 選択中バックエンドの欄だけ有効。 |

設定（バックエンド、モデル、尺、アスペクト比、画質、音声、CLI
パス）は保持されます。プロンプトとAPIキーは保存されません。

**Generate** では課金前に確認ダイアログが出ます。進捗はダイアログ
内に表示。**Cancel** はローカルの待機を止めるだけで、送信済み
ジョブはPixVerse側で完了・課金される場合があります。完了すると
`Imported: <ファイル名>` と表示され、Project Filesにサムネイル
付きで現れます。

## 4. モデル選び

- **seedance-2.0-fast** — 高速で動きが良い。下書きの既定として
  実測済み（5秒・720p＝135クレジット）。
- **seedance-2.0-standard / 2.5** — 高品質寄り、遅く高コスト。
- **pixverse-v7** — PixVerseの旗艦。長尺や会話劇寄りのショットに強い。
  価格体系はサードパーティーモデルと別。
- **kling-3.0-pro / kling-o3-pro / kling-4.0** — 人物の動きと
  物理表現に強い。
- **veo-3.1-fast / lite / standard** — 実写感と音声。
- **wan-3.0** — スタイライズ／アニメ寄り。
- **v6 / pixverse-c1** — 安価なPixVerse系。テスト向き。

正確な価格はアカウント側にあり変動するため、ダイアログはCLI
バックエンドの金額を捏造しません。予算管理は生成前後に
`pixverse account info` で確認してください。

## 5. プロンプトのコツ

- **1ショット1アイデア。** 被写体＋動作＋カメラ＋光：
  「Snowy neon street at dusk, gentle snowfall, warm shop lights,
  slow dolly forward, cinematic」
- **カメラに動詞を。** 「slow dolly forward」「orbit left」
  「static tripod」「handheld follow」など。
- **場面でなく動きを書く。** 「波が桟橋に打ち寄せる」は動きますが
  「桟橋」だけでは静止しがちです。
- **文字は画面に入れない**のが無難。看板やロゴは溶けやすいので、
  タイトルは後からOpenShotで載せる。
- **参照画像は開始フレームのアンカー。** 構図・キャラクター・色調
  が引き継がれるので、プロンプトは「何が動くか」を書く。
- **アスペクト比を参照画像に合わせる。** 16:9参照を9:16生成に
  入れるとクロップ／再構成で被写体が歪みます。
- 参照ファイルはPNG/JPEG/WebP、4096×4096・20MBまで（CLIが圧縮）。
  ぼやけた拡大画像より、鮮明で明るい参照が効きます。

## 6. クレジットを無駄にしない運用

1. **5秒・720p・高速モデルで下書き。** 動きと構図だけ判定する。
2. **直すのは尺でなくプロンプト。** 一度に1変数だけ変えると
   何が効いたか分かる。
3. **決まったショットにだけ投資。** 高画質・長尺で再生成するか、
   承認済みクリップをPixVerseでアップスケール。
4. **バリエーションは意図的に。** Generateのたびに新規課金で、
   無料リロールはありません。良いプロンプトはプロジェクト横の
   テキストに残して再現可能に。
5. 残高確認は `pixverse account info`。日次クレジットから先に
   消費されます。

## 7. 編集ワークフローのコツ

- 生成クリップは通常の取り込み素材と同じ扱い。トリム、速度変更、
  トランジション、タイトル、音声をタイムラインで自由に。
- シーケンスは**長尺1本より短いショット複数**（5〜10秒）が安全。
  悪いショットだけ直せて、カットがモデルのドリフトを隠します。
  前クリップの最終フレームを書き出してProject Filesに入れ、
  次の生成で **Project image** に選ぶと連続性が保てます。
- プロジェクトのアスペクト比・解像度を生成設定と揃えると
  書き出し時のスケーリング事故が減ります。
- ファイル名は `pixverse-<モデル>-<日時>.mp4`。Project Files側で
  名前を変えてもディスク上のファイル名はそのままです。

## 8. トラブルシューティング

| 症状 | 対処 |
|---|---|
| 「PixVerse CLI not found」 | `npm install -g pixverse`、または **CLI path** にフルパス。Windowsではインストール後にOpenShotを再起動してPATHを反映。 |
| 認証エラー（終了コード3） | `pixverse auth login` を再実行。セッションは約30日で切れます。 |
| クレジット不足（終了コード4） | `pixverse account info` で確認しpixverse.aiで補充。CLIではWeb／CPPクレジットが使え、APIクレジットは使えません。 |
| 生成失敗（終了コード5） | 尺・画質・参照・音声の組み合わせをモデルが拒否。短く、低画質に、または音声を切って再試行。 |
| 入力エラー（終了コード6） | 参照ファイルの存在と形式・サイズを確認。厳しいプロキシ／ファイアウォール環境では参照画像の**アップロードだけ**TLSエラーになることがあります（テキスト生成は通る）。別ネットワークを試すか、PixVerseアカウント内にある画像を使ってください。 |
| タイムアウト（終了コード7等） | 長尺・高画質は待機上限を超えることがあります。ジョブはアカウント側で完了している可能性があるので、再生成（二重課金）の前にpixverse.aiを確認。 |
| 取り込めたがプレビューが黒い | プレビューキャッシュの問題が多い。再生位置を動かすか再配置。ファイル自体は標準H.264/yuv420pです。 |

## 9. 制限事項（試作版）

- 参照画像は1枚のみ。参照動画・音声、マルチショット、シード、
  ネガティブプロンプトは未対応（CLI自体はもっと多機能）。
- CLIバックエンドの残高表示・正確な事前見積もりはなし。
- Cancelはサーバー側ジョブの取消・返金にはならない。
- Developer APIバックエンドは骨格のみ（別勘定クレジット、
  PixVerseモデル専用、キーはメモリ保持のみ）。

## 10. 商標について

PixVerseは各権利者の商標です。ダイアログのロゴは公式ブランド
ページ https://pixverse.ai/en/brand のファイルを無改変で使用
しています。本フォークはPixVerseと提携・推奨関係にありません。
生成物はPixVerseの規約に従い、投稿先が求める場合はAI生成
コンテンツの表示を行ってください。
