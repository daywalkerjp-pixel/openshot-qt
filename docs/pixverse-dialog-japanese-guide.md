# OpenShot PixVerse Edition 日本語解説（表記対応表）

ダイアログは全て英語表記です。画面の英語と意味の対応表です。

## 作業手順（導線）

| 英語表記 | 意味 |
|---|---|
| 1 Choose method | 1. 方式を選ぶ |
| 2 Describe the shot | 2. カットを説明する |
| 3 Model and settings | 3. モデルと設定 |
| 4 Check credits and generate | 4. 残高を確認して生成 |

## 方式（Method）

| 英語表記 | 意味 |
|---|---|
| Video (text/image to video) | 動画生成（文章／画像から動画） |
| Transition (first + last frame) | 最初と最後の画像をつなぐ動画 |
| Reference (multi-image/video/audio) | 複数の参照画像・動画・音声を使う生成 |
| Edit source video | 元動画を編集する生成 |
| Image (text/image to image) | 画像生成（文章／画像から画像） |
| Upscale to 2160p | 2160pへ高画質化 |

## 入力欄

| 英語表記 | 意味 |
|---|---|
| Source video | 元動画（Edit／Upscale用、続き生成の元にもなる） |
| Browse... | ファイルを選ぶ |
| Continue from last frame | 元動画の最終フレームを参照にして続きを作る |
| Ref videos / Ref audios | 参照動画／参照音声（; 区切りで複数） |
| Prompt | 生成の説明文 |
| Prompt history... | 過去のプロンプト履歴 |
| Copy prompt | プロンプトをコピー |
| Camera move... | カメラの動きの定型文を挿入 |
| Filter models... | モデル名で絞り込み |
| Model | モデル |
| Duration (s) | 長さ（秒） |
| Aspect | 画面比 |
| Quality | 画質 |
| Reference images | 参照画像（複数可、ドラッグ＆ドロップ可） |
| Add images... / Remove selected / Clear | 画像追加／選択削除／全消去 |
| Generate audio | 音声も生成 |
| Backend | 生成の経路（Mock=お試し、PixVerse CLI=本番） |
| Multi-shot | 複数カット構成 |
| Off-peak pricing | 閑散時間の割引価格 |
| Relax mode | 緩和モード（アカウント権限が必要） |
| Transparent bg (image) | 透明背景（画像方式のみ） |
| Count | 生成枚数／本数 |
| Seed (0=random) | 乱数の種（0でランダム） |
| CLI path | PixVerse CLIの場所 |
| API key | 開発者APIキー（通常は不要） |
| Credits | クレジット残高 |
| Refresh balance | 残高を更新 |
| Open output folder | 出力フォルダを開く |
| Add to queue | 生成キューに追加 |
| Generate | 生成する |
| Cancel / Close | 中止／閉じる |
| Ready. / Imported | 準備完了／取り込み完了 |

## 注意

- 生成は自分のPixVerseアカウントのクレジットを使います。
  最初は5秒・720pで試してください。
- 参照画像が2枚以上のVideo方式では、番号ラベル付きの
  ボード画像に合成して送ります。プロンプトでは
  @image1、@image2 の番号で役割を指定してください。
