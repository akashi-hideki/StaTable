# StaTable ハンズオンチュートリアル（画面ガイド版）

- **対象バージョン**: StaTable v3.7.0
- **ゴール**: StaTable の GUI 操作だけで多層ステートマシンを設計し、MISRA C:2012 コード生成・ロール関数 C 実装・ビルド文法チェック・UART 通信モニタまで一気通貫で習得します（**XML の手書きは不要**です）。
- **言語**: [English](TUTORIAL_en.md) | [日本語](TUTORIAL_ja.md) | [简体中文](TUTORIAL_zh.md)

![StaTable v3.7.0 デモ動画](../images/demo.gif)

---

## 全体の流れ

1. **プロジェクトの作成／読み込み**（新規ウィザード `Ctrl+N` またはサンプルを開く）
2. **グローバル変数・フラグの定義**（`Global definitions`）
3. **状態遷移マトリクス** と **状態アクション（Entry/Exit/Do）** のGUI編集
4. **設計バリデーション** ＆ **無料プラン対応 AI プロンプト支援**
5. **MISRA C:2012 コード生成**（**UART 通信モニタ** を有効化）
6. **ロール関数ワークベンチ** でブロック単位に C 実装＆閉じる前にビルド文法チェック
7. **通信モニタ GUI（`StaTableMonitorGUI`）** で MCU 変数をリアルタイム監視＆`.psblog` 記録

---

## Step 1: プロジェクトを作成する（またはサンプルを開く）

**`Ctrl+N`**（または **File → New Project...**）を押すと **New Project Wizard** が開きます。

![新規プロジェクトウィザード](../images/10_new_project_wizard.png)

- 組込み開発の標準構成なら **3-Layer (Driver / Middleware / Application)** を選択します（単層で試す場合は **Basic**）。
- すぐに実例を触りたい場合は **File → Open** から 7 層サンプル **`code/docs/samples/cooking_heater_controller.xml`** を開いてください：

![StaTable メイン画面](../images/01_main_window.png)

**メイン画面の見方：**
- **層タブ（上部）**: 各タブが 1 つの層（`DriverInput`, `DriverOutput`, `MwOven`, `Application` 等）です。優先度番号が小さい層から先に実行されます。
- **状態遷移マトリクス（左上）**: 行＝イベント（`[Q]` はキューイベント）、列＝状態。
- **ライブ Mermaid 状態遷移図（左下）**: マトリクスを編集すると自動で状態遷移図が更新されます。
- **右パネル**: 現在の層の **State list** と **Role function** を一覧表示します。

---

## Step 2: グローバル変数・フラグを定義する

ツールバーの **Global definitions** を開いて、層をまたいで共有する変数（`SystemContext_t`）を登録します。

![グローバル定義ダイアログ](../images/07_global_definitions.png)

1. **Title**、**Name**（例：`oven_target_temp`, `heater_top_duty`, `thermistor_top`）、**Type**（`uint8_t`, `uint16_t`, `int32_t`, `float` 等）、**Unit**、**Initial value** を入力します。
2. ここで登録した変数は、生成される C ロール関数内で自動的にローカルポインタ（`*oven_target_temp`, `*heater_top_duty`）として使えるようになり、Step 8 の **UART 通信モニタ** からもリアルタイム読み出し対象になります。

---

## Step 3: マトリクス上で状態遷移を編集する

状態遷移マトリクスの任意のセル（イベント × 状態）をダブルクリックすると、**遷移エディタ** が開きます。

![遷移エディタ](../images/11_transition_editor.png)

1. **Add row** で遷移を追加します。
2. **Title**、**Condition**（ガード条件）、**Action**（実行するロール関数）、**Target**（遷移先状態）、**Mode**（`Commit` / `Tentative`）を設定します。
3. **OK** を押すと、マトリクスと左下の **Mermaid 状態遷移図** が即座に更新されます。

---

## Step 4: 状態アクション（Entry / Exit / Do）を設定する

右パネルの **State list** から状態（例：`PidHeating`）を選び、**State Actions** ダイアログを開きます。

![状態アクションダイアログ](../images/12_state_actions.png)

- **Entry** / **Exit** / **Do** タブを切り替えてアクションを登録します。
- **`+ Add`** を押し、**Type**（`role` または `fire_event`）と **Target** をプルダウンから選ぶだけでタイプミスなく設定できます。
- 下部ボタンからロール関数やイベントの新規作成・編集もその場で行えます。

---

## Step 5: 設計バリデーション ＆ 無料プラン AI プロンプト支援

ツールバーの **Validation / AI diagnosis** を押すと、11 カテゴリ・35 ルールでモデル全体を自動チェックします（到達不能状態、未使用イベント、初期状態未設定など）。

![バリデーションダイアログ](../images/08_validation_dialog.png)

設計の相談や C コード作成を AI に支援してもらいたいときは、下部の **`Open AI Prompt Assistant (Free Plan)...`**（または **`Ctrl+Shift+A`**）を開きます：

![AI プロンプト支援](../images/05_ai_prompt_freeplan.png)

1. **API キー不要**: **任意の AI チャットツール**（Qwen・DeepSeek 等の国内利用可能な AI サービスや各種無料 Web AI を含む）に収まるようオフラインでコンテキストを自動圧縮（`Compact` / `Medium` / `Large`＋トークン目安を表示）します。対応環境で `GEMINI_API_KEY` を設定している場合は直接 API 実行も可能です。
2. **Goal 入力**: 通常時は 1 行サマリーで表示され、**ダブルクリック** または **`Edit...`** で大きな複数行 Goal エディタ（**`Ctrl+Enter`** で保存）が開きます：

![複数行 Goal エディタ](../images/06_ai_goal_editor.png)

3. **安全な 2 ペイン抽出（`2a` → `2b`）**: Web AI の返答全文（説明文込みで OK）を **`2a. Raw AI Reply`** に貼り付けると（**`Paste Clipboard & Extract`**）、実際に適用される構文検証済みのコード／JSON だけが **`2b`** に抽出され、確認してから **Step 3 適用ボタン** で反映できます。

---

## Step 6: MISRA C:2012 コード生成（通信モニタを有効化）

ツールバーの **Code generation** を開いて C99 / MISRA C:2012 コードを生成します。

![コード生成ダイアログ](../images/09_code_generation.png)

1. **Output directory** を指定し、**Merge: Enabled** になっていることを確認します（以降の再生成でもユーザーコードが保護されます）。
2. **`Generate comm_monitor code (ASCII GET protocol)`** にチェックを入れると、UART 経由で変数を監視できる通信モニタ用 C コードも同時に生成されます。
3. **Code generation** を押して下部プレビューを確認し、**Save** で出力します。

---

## Step 7: ロール関数ワークベンチで C 実装 ＆ ビルド文法チェック

ツールバーの **Role functions（`Ctrl+Shift+R`）** を開きます。

![ロール関数ワークベンチ](../images/02_role_workbench.png)

1. 出力先フォルダが未設定なら **`Locate C Folder...`** で Step 6 のフォルダを指定します。
2. **処理ブロックを組み立てる（`1. Block Outline`）**:
   - `+ Add Block` や `Preset...`（`Guard -> Logic -> Output` 等）で処理の流れを作ります（単純な関数は 1 ブロック `Main` のままで OK）。
   - リスト上のブロックを **ダブルクリック / `F2`** でそのままリネームできます。
3. **選択ブロックの C コードを記述する**:
   - エディタ内で **右クリック**（または `Insert Symbol...`）すると、`*var`・`EVENT_...`・リテラル・`ret = 0;` をカーソル位置へ挿入できます。
   - ブロック内で追加したローカル変数（`err`, `duty_cmd` 等）は **ボタン不要で先頭の `0. [Locals]` へ自動集約** されます（`0. [Locals]` をクリックすれば型や初期値を微調整可能）。
   - 右側の **大型ライブ Full C Function プレビュー** には常に関数全体が表示され、編集中のブロックがハイライトされます。
4. **閉じる前のビルド文法チェック**:
   - **`Validate C`** / **`Save C Body`** / **`Check & Close`** 時に、`gcc` / `clang -std=c99 -fsyntax-only`（コンパイラ未導入時は静的チェック）でビルド文法を検証します。
   - セミコロン漏れやコロン `:` 誤記などのエラーがあると、**赤いエラーバナー**（ブロック名・行・列・`^` ポインタ）・ブロック一覧の **`[ERR]`**・両エディタの赤ハイライトでエラー箇所を即座に表示し、該当行へ自動ジャンプします：

![C ビルド文法エラー表示](../images/03_role_syntax_error.png)

5. **PowerSimBuilder 連携（参照専用タブ）**:
   - 2 つ目の **Python Reference (PowerSimBuilder)** タブで `*_powersim.py` または `.psbrole.json` を紐付けると、PowerSimBuilder で検証済みの Python ロジックを参照しながら **`Draft C from Python (Offline)`** または **`Port Python -> C with AI...`** で C 側へ反映できます：

![PowerSimBuilder Python 参照](../images/04_role_python_ref.png)

---

## Step 8: UART 通信モニタ機能（`comm_monitor`）でライブ監視する

Step 6 で **`Generate comm_monitor code (ASCII GET protocol)`** を有効にして生成したファームウェアには、Step 2 で定義したすべてのグローバル変数を UART 経由で読み出せる軽量な通信モニタ層が組み込まれます。

### 8.1 通信プロトコルの概要（ASCII・読み取り専用 GET）
- **フレーム形式**: `STX (0x02)` + ASCII コマンド + `CR (0x0D)` + `ETX (0x03)`（テキストベースで解析が容易・安全のため書き換えコマンド `SET` なしの読み取り専用）。
- **対応コマンド**:
  - `PING` — MCU との疎通確認（`PONG` を返答）
  - `LIST` — 登録済みグローバル変数の一覧（ID・変数名・C 型）を取得
  - `GET <id>` — `SystemContext_t` 内の変数の現在値を取得
  - `HELP` — コマンド一覧を表示
- **ポーリング制御**: PC 側が周期制御（最小 100 ms / 既定 200 ms）するため、MCU 側の CPU 負荷を一定以下に抑えられます。

### 8.2 PC 側モニタ GUI（`StaTableMonitorGUI`）の使い方
実機 MCU が手元になくても、内蔵の **Simulator モード** で今すぐ動作を体験できます：

```bash
python -m statable_monitor_gui
```
（※ スタンドアロン EXE 版 `StaTableMonitorGUI.exe` からもそのまま起動できます。）

![通信モニタ GUI](../images/13_comm_monitor_gui.png)

1. **Simulator で試す**: **`Simulator`** にチェックを入れたまま **`Connect`** を押します（`Connected: SIM@115200`）。
2. **実機 MCU と接続する**: `Simulator` のチェックを外し、**`R`** ボタンで COM ポートを再スキャンしてポート番号・ボーレート（既定 `115200`）を選び **`Connect`** を押します。
3. **ライブ値の表示**: 左側で **`Refresh LIST`** → **`Select all`**（または監視したい変数を選択）を押すと、右側の **`Live values`** テーブルに現在値がリアルタイム表示されます。
4. **`.psblog` ログ記録 ＆ PowerSimBuilder 波形表示**:
   - 下部の **psblog Logging** で **Period (ms)**（例：`200`）と **Max samples** を設定し、**`Start Log...`** を押すと `.psblog` 形式で時系列ログを記録できます。
   - 保存した `.psblog` ファイルは **PowerSimBuilder** でそのまま開いて波形プロットし、シミュレーション結果と実機波形を比較できます。

### 8.3 Python SDK（`statable_monitor`）からの自動取得
テスト自動化スクリプトから MCU 変数を読み取ることも簡単です：

```python
from statable_monitor import StaTableMonitor

with StaTableMonitor.connect("COM3", baudrate=115200) as mon:
    print(mon.ping())
    print(mon.list_variables())
    vals = mon.get_many(["oven_current_temp", "heater_top_duty"])
    print(vals)
```

---

## Step 9: 設計変更と安全な反復開発

仕様が変わったときも手順はシンプルです：
1. StaTable の GUI 上で状態・遷移・変数を修正する。
2. **Code generation → Save**（**Merge: Enabled**）でコードを再生成する。
3. `STABLE_USER_CODE_START..END` 内に書いたロール関数実装（`[Locals]`・ブロック構成）は自動保護され、同時に `comm_monitor` の変数テーブルも最新状態へ自動更新されます。

ロール関数実装の詳細ルールは [ユーザーコード作成ガイド](../USER_CODE_GUIDE_ja.md) および [ユーザーズマニュアル](../USERS_MANUAL_ja.md) をご参照ください。
