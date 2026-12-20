# StaTable ユーザーズマニュアル

- **対象バージョン**: StaTable v3.7.0
- **想定読者**: MISRA C:2012 準拠の状態遷移設計・C コード生成を行う組込みエンジニア
- **言語**: [English](USERS_MANUAL_en.md) | [日本語](USERS_MANUAL_ja.md) | [简体中文](USERS_MANUAL_zh.md)

![StaTable v3.7.0 デモ動画](images/demo.gif)

---

## 目次

1. [概要とクイックスタート](#1-概要とクイックスタート)
2. [メイン画面と多層ステートマシン設計](#2-メイン画面と多層ステートマシン設計)
3. [グローバル定義（SystemVariables・フラグ・割り込み）](#3-グローバル定義systemvariablesフラグ割り込み)
4. [ロール関数ワークベンチと C ユーザーコード編集](#4-ロール関数ワークベンチと-c-ユーザーコード編集)
5. [C ビルド文法チェックとエラー箇所の可視化](#5-c-ビルド文法チェックとエラー箇所の可視化)
6. [PowerSimBuilder 連携（Python 参照専用タブ）](#6-powersimbuilder-連携python-参照専用タブ)
7. [設計バリデーションと無料 AI プロンプト支援](#7-設計バリデーションと無料-ai-プロンプト支援)
8. [MISRA C:2012 コード生成と再生成時のコード保護](#8-misra-c2012-コード生成と再生成時のコード保護)
9. [ショートカット一覧とコマンドリファレンス](#9-ショートカット一覧とコマンドリファレンス)

---

## 1. 概要とクイックスタート

**StaTable** は、組込みシステム向けの **状態遷移表（マトリクス）設計ツール** および **MISRA C:2012 配慮 C99 コード生成器** です。

### 主な特長
- **多層アーキテクチャ**: Driver / Middleware / Application など複数の層（例：7 層構成の複合調理家電）を優先度順に設計・実行できます。
- **マーカーによるユーザーコード保護**: `/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` 内に記述した C 実装は、状態遷移表を変更してコードを再生成しても失われません。
- **ブロック思考のロール関数ワークベンチ（`Ctrl+Shift+R`）**: 処理ブロックを先に設計し、ブロック名をリスト上で直接編集、追加ローカル変数は先頭 `[Locals]` に自動集約、大型ライブ Full Function プレビューを見ながら編集し、閉じる前に `gcc`/`clang` でビルド文法チェックできます。
- **無料プラン対応ハイブリッド AI プロンプト支援（`Ctrl+Shift+A`）**: API キー不要でオフライン生成したプロンプトを**任意の AI チャットツール**（Qwen・DeepSeek 等の国内利用可能な AI サービスや各種無料 Web AI を含む）で使える構成を主軸としつつ、対応環境では `GEMINI_API_KEY` 無料枠での直接実行にも対応します。

### 起動方法
- **Windows ポータブル版**: `StaTable-CookingHeater-Package-v<ver>.zip` を展開し、`StaTable\StaTable.exe` を実行します。
- **Python 環境から起動**:
  ```bash
  pip install statable[gui]
  python -m statable
  ```
- **表示言語の切替**: メニューバーの **Language / 语言** から **English**・**简体中文**・**日本語** を切り替えられます。

---

## 2. メイン画面と多層ステートマシン設計

![StaTable メイン画面](images/01_main_window.png)

### 画面構成
1. **メニューバー・ツールバー**:
   - **Global definitions / Type definitions / Event definitions / Interrupt settings / Layer settings**: プロジェクト共通の変数・型・イベント・割り込み・層優先度を設定します。
   - **Role functions（`Ctrl+Shift+R`）**: ロール関数ワークベンチを開きます。
   - **Validation / AI diagnosis**: 11 カテゴリ・35 ルールの設計検証を実行します。
   - **AI Prompt（`Ctrl+Shift+A`）**: 無料プラン対応 AI プロンプト支援ダイアログを開きます。
   - **Code generation / Generation settings / Save generated code**: C99 / MISRA C:2012 コード生成と設定を行います。
2. **層タブ（Layer Tabs）**: 各タブが 1 つの層（ステートマシン）を表します。優先度番号が小さい層から順に実行されます。
3. **状態遷移マトリクス（左上）**:
   - 行＝イベント（キューイベントは `[Q]` 表示）、列＝状態。
   - セルをダブルクリックして遷移先・ガード条件・アクション・セル内遷移関係を設定します。
4. **ライブ Mermaid 状態遷移図（左下）**: マトリクス編集に合わせて状態遷移図を自動描画します。
5. **設定パネル（右）**: 現在の層の **State list**（`Entry` / `Exit` / `Do` アクション含む）と **Role function** 一覧を管理します。

---

## 3. グローバル定義（SystemVariables・フラグ・割り込み）

ツールバーの **Global definitions** から、全層で共有する `SystemContext_t` の変数とイベントフラグを定義します。

![グローバル定義ダイアログ](images/07_global_definitions.png)

- **Global variables（SystemVariables）**: 変数名・C 型（`uint8_t`, `uint16_t`, `int32_t`, `float`, 配列等）・単位・初期値・グループ・説明を定義します。
- **C 関数内での自動ローカルポインタ展開**: 定義した SystemVariables は各ロール関数の先頭に `T *const <var> = &ctx->data.<var>;` として自動展開されるため、ユーザーコードでは `*<var>`（配列は `<var>[i]`）で安全に読み書きできます。
- **Event flags**: 層間で共有するフラグや状態値を定義できます。

---

## 4. ロール関数ワークベンチと C ユーザーコード編集

ツールバーの **Role functions（`Ctrl+Shift+R`）** を開くと、全層のロール関数を一覧しながら、関数全体の C コードをリアルタイムで確認しつつ実装できます。

![ロール関数ワークベンチ](images/02_role_workbench.png)

### 固定 C シグネチャ仕様
StaTable が生成するロール関数のシグネチャは固定です：
```c
int RoleFunc_<Layer>_<PascalName>(
    const TransitionContext_<Layer>_t *transition,
    SystemContext_t *ctx
)
```
ユーザーコード領域内では以下が宣言済みです：
- `from_state`, `event`, `transition_id`（ISR 呼び出し対応の NULL ガード済み）
- ローカルポインタ `T *const <var> = &ctx->data.<var>;`（スカラー変数は `*<var>` で参照・代入）
- `int ret = 0;`（正常／真＝`0`、エラー／偽＝`0` 以外（例：`-1`）を代入）

### ブロック思考での編集手順
1. **左ペイン：ロール関数一覧**
   - キーワード検索・層フィルタ・`Stubs only` で未実装関数を素早く絞り込めます（`C` 列・`PSB` 列で実装状況を表示）。
   - **Float List** を押すと関数一覧を独立フローティングウィンドウへ切り離し、右側のワークベンチを画面幅いっぱいに使えます（**Dock List** で再結合）。
2. **中央上：ブロック一覧（`1. Block Outline`）**
   - まず処理手順のブロックを作成します（**`+ Add Block`** または **`Preset...`** から `Single Block (Main)` / `Guard -> Logic -> Output` / `Read -> Process -> Write` を選択）。
   - **ブロック名の直接編集**: リスト上のブロックを **ダブルクリック** または **`F2`**（右クリック → `Rename Block (F2)`）でその場でリネームできます。
   - 1 ブロック（`Main`）のみの場合は、余計なブロック区切りコメントを出さず純粋な C コードだけを出力します。
3. **先頭の編集可能 `[Locals]` 領域（`0. [Locals]`）— ローカル変数の自動集約**
   - ブロック内で追加ローカル変数を宣言・代入すると（例：`int32_t err = *oven_target_temp;` や `duty_cmd = 50;`）、**ボタンを押すことなく自動で先頭の `0. [Locals]` に宣言が集約**されます（C89 / MISRA 準拠の先頭宣言スタイル）。
   - **`0. [Locals]`** をクリックすれば、自動推定された型や初期値を自由に編集できます（例：`int32_t duty_cmd = 0;` → `uint8_t duty_cmd = 0U;`）。
4. **中央下：選択ブロックの C エディタ**
   - 選択中ブロックの処理だけを集中的に記述します。
   - **右クリック**（または **`Insert Symbol...`**）から、`*var`・`EVENT_<Layer>_...`・リテラル・`from_state`/`event`/`ret = 0;` をカーソル位置へ挿入できます。
   - **`AI Fill Block...`** を押すと、全ブロック構成を AI に伝えたうえで選択中ブロックだけの C コード生成を支援します。
5. **右ペイン（幅約 60%・全高）：大型ライブ Full C Function プレビュー**
   - 編集中も常に関数全体を表示し、選択中のブロック（または `[Locals]`）を水色でハイライトします。使用中の SystemVariables / Events / Literals も自動検出して反映します。
   - **`Save C Body`** でビルド文法チェックを通したうえで `STABLE_USER_CODE_START..END` 内に安全保存します。

---

## 5. C ビルド文法チェックとエラー箇所の可視化

生成コードがそのままビルドできることを保証するため、**`Validate C`**・**`Save C Body`**、および **ダイアログを閉じる前（`Check & Close` / ウィンドウ `×` / `Esc`）** に自動で C ビルド文法チェックを実行します。

![C ビルド文法エラー表示](images/03_role_syntax_error.png)

### チェック方式
1. **実 C コンパイラによる文法検証（`gcc` / `clang -std=c99 -fsyntax-only -Wall`）**: `PATH` 上に `gcc` または `clang` がある場合、プロジェクトの全 `SystemVariables`・`States`・`Events`・`Literals` を含む自己完結 C99 翻訳単位で実際のコンパイル文法チェックを行います（`#line 1 "user_code.c"` により正確な行・列番号を特定）。
2. **静的フォールバック**: コンパイラ未導入環境でも、括弧対応・重複ローカル変数・セミコロン漏れ／コロン `:` 誤記を静的チェックで検出します。

### エラー箇所の可視化と自動ジャンプ
構文エラー（例：末尾の `;` が `:` になっている等）を検出すると：
- **赤いエラーバナー**（Full Function プレビュー上部）に `[Block 3: Apply outputs] line 2, col 41: ...` と該当行・`^` ポインタを表示します（修正中も消えずに参照可能）。
- **ブロック一覧に赤字 `[ERR]`** を表示します。
- **エラーブロックへ自動ジャンプ＆両エディタ赤ハイライト**: 該当ブロックへ自動移動し、ブロックエディタと Full C Function プレビューの両方でエラー行を赤背景ハイライトし、カーソルをエラー位置へ移動します。
- **閉じる前の保護**: `Check & Close` 時にエラーがあれば **`Stay & Fix`**（既定）でそのまま修正へ戻れます。文法 OK かつ未保存変更がある場合は **`Save & Close`** を案内します。

---

## 6. PowerSimBuilder 連携（Python 参照専用タブ）

PowerSimBuilder でシミュレーション検証した Python ロジックを、StaTable の C 実装へスムーズに反映できます。

![PowerSimBuilder Python 参照](images/04_role_python_ref.png)

- **`Link PowerSimBuilder...`** から PowerSimBuilder のコントローラファイル（`*_powersim.py`）またはポータブルパック（`.psbrole.json`）を紐付けます（リンク先パスは自動保存されます）。
- **Python Reference (PowerSimBuilder)** タブは **参照専用** です。Python の編集は PowerSimBuilder 側で行い、StaTable 側では以下のボタンで C ワークベンチへ取り込みます：
  - **`Draft C from Python (Offline)`**: オフライン AST 変換により `self.globals["var"]` → `*var`、`return` → `ret = ...;` を自動変換し、ローカル変数も `[Locals]` へ自動集約します。
  - **`Port Python -> C with AI...`**: Python 参照コードから MISRA C:2012 準拠 C コードへ移植する AI プロンプトを自動生成します。
- **`Role Pack...`**（`.psbrole.json` の Export / Import）により、チーム間や PowerSimBuilder 間でロール関数を簡単に受け渡せます。

---

## 7. 設計バリデーションと無料 AI プロンプト支援

### 7.1 設計バリデーション（`Validation / AI diagnosis`）
到達不能状態・未使用イベント・初期状態未設定・未使用ロール関数・タイマ／フラグ／キュー整合など、11 カテゴリ・35 ルールでモデルを診断します。

![バリデーションダイアログ](images/08_validation_dialog.png)

ダイアログ下部の **`Open AI Prompt Assistant (Free Plan)...`** から、検出された診断結果をそのまま AI プロンプトへ引き継げます。

### 7.2 無料プラン対応ハイブリッド AI プロンプト支援（`Ctrl+Shift+A`）

![AI プロンプト支援](images/05_ai_prompt_freeplan.png)

1. **Web AI 無料プラン最優先（API キー不要）**:
   - モード（`auto`, `diagnosis`, `role_c`, `design_review`, `custom`）を選択します。
   - プロンプトおよびプリセット言語はアプリ UI 言語（`en` / `zh` / `ja`）と自動連動します（手動切替も可）。
   - **コンテキスト自動圧縮**: 無料チャットの文字数制限に収まるよう関連要素だけを抽出し、文字数・推定トークン数・サイズ目安（`Compact` / `Medium` / `Large`）をリアルタイム表示します。
   - **`Copy Prompt`** で任意の AI チャットツール（Qwen・DeepSeek 等の国内利用可能な AI サービスや各種無料 Web AI）へ貼り付けて実行できます（対応地域向けには **`Copy & Open Gemini Web`** / **`Copy & Open ChatGPT`** / **`Copy & Open Claude`** ボタンもあります）。
   - `GEMINI_API_KEY` を設定済みの場合は **`Run Gemini API (if key set)`** で直接呼び出すことも可能です。
2. **1 行 Goal サマリー＋複数行 Goal エディタ**:
   - 通常時は 1 行サマリーで画面をすっきり保ち、**ダブルクリック** または **`Edit...`** で大きな複数行エディタ（**`Ctrl+Enter`** で保存）を開けます。

   ![複数行 Goal エディタ](images/06_ai_goal_editor.png)

3. **2 ペイン抽出プレビュー（`2a` → `2b`）＋明示的 Step 3 適用バー**:
   - AI のチャット返答全文（説明文や Markdown 込みで OK）を **`2a. Raw AI Reply`** へ貼り付けます（**`Paste Clipboard & Extract`** で 1 クリック貼り付け＆抽出）。
   - **`2b. Extracted Valid Output`** には、実際に適用されるクリーンかつ構文検証済みの C コードまたは JSON 変更案のみを表示します（必要に応じて微調整可能）。
   - 内容を確認してから **Step 3 適用ボタン** を押して安全に反映します。

---

## 8. MISRA C:2012 コード生成と再生成時のコード保護

ツールバーの **Code generation** から、C99 / MISRA C:2012 ソースコードのプレビューと出力を行います。

![コード生成ダイアログ](images/09_code_generation.png)

### 主な設定項目
- **フォルダ構成（Folder Structure）**: `by_layer`（層別フォルダ＋共通ランタイム：CookingHeater パッケージ標準）、`by_type`（`include/`・`src/` 分離）、`flat`。
- **OS 種別（OS Type）**: `NonRTOS`（ベアメタル）または RTOS 向け OSAL 抽象化（`osal.h` / `osal.c`）。
- **マージモード（既定で有効）**: 既存の出力先へ再生成する際、`/* [[STABLE_USER_CODE_START:...]] */ .. /* [[STABLE_USER_CODE_END:...]] */` および `/* [[STABLE_USER_CODE_TAIL_START]] */` 内の実装（`[Locals]` やブロック構成を含む）を自動でマージ保護します。
- **通信モニタ（Comm Monitor / v3.6.0+）**: UART ASCII GET プロトコル（`PING` / `LIST` / `GET` / `HELP`）を生成し、`StaTableMonitorGUI`（`python -m statable_monitor_gui`）・`statable-monitor` Python SDK・PowerSimBuilder `.psblog` 波形表示と連携できます：

![通信モニタ GUI](images/13_comm_monitor_gui.png)

---

## 9. ショートカット一覧とコマンドリファレンス

### GUI ショートカット

| ショートカット／操作 | 機能 |
|---|---|
| `Ctrl+N` | 新規プロジェクトウィザード |
| `Ctrl+O` / `Ctrl+S` | プロジェクト XML を開く／保存 |
| `Ctrl+Shift+R` | ロール関数ワークベンチ＆C エディタを開く |
| `Ctrl+Shift+A` | 無料プラン対応 AI プロンプト支援を開く |
| ブロック一覧で `F2` またはダブルクリック | ブロック名を直接リネーム |
| C エディタ内で右クリック | `*var` / `EVENT_...` / リテラル / コンテキスト変数を挿入 |
| Goal 欄をダブルクリック | 複数行 Goal エディタを開く（`Ctrl+Enter` で保存） |

### CLI・自動化コマンド

```bash
# GUI を起動
python -m statable

# XML から C コードを CLI 生成
python code/tools/gen_output_from_xml.py --xml code/docs/samples/cooking_heater_controller.xml --out output

# マニュアル・チュートリアル用スクリーンショットと demo.gif を自動再生成
python code/tools/capture_doc_screenshots.py --enable-mermaid

# Windows ポータブルバイナリ ZIP（StaTable-CookingHeater-Package-v<ver>.zip）をビルド
python code/tools/build_release_package.py --version 3.7.0

# スモークテスト（レベル 0〜3）
python -m statable --smoke-test --smoke-level=3
```
