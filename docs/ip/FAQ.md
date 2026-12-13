# StaTable 想定質問と回答（FAQ）

**更新日**: 2026-12-13（v3.7.0 対応）
**用途**: 中国・アジア・英語圏の企業および技術者からの問い合わせ対応
**対象**: WeChat、メール、GitHub Issues

---

## 1. 製品概要

### Q1-1: StaTable とは何ですか？

**A**: StaTable は、組込みシステム向けの状態機械設計ツールです。
GUI で多層状態遷移とロール関数（Role Function）を設計すると、MISRA C:2012 に準拠した C99 コードを自動生成します。さらに **PowerSimBuilder** との連携や UART 通信モニターにも対応しています。

### Q1-2: 主な機能は？

**A**:
- 七層アーキテクチャ（Application + 4 Mw + Driver I/O）
- 表駆動型コード生成（状態 × 事件行列 → C99）
- **Block-First ロール関数ワークベンチ（v3.7.0、PowerSimBuilder 連携）**：PowerSimBuilder の Python 実装（`*_powersim.py` / `.psbrole.json`）を並べて参照しながら C 実装を作成・`gcc`/`clang` でリアルタイム文法チェック
- **Free-Plan ハイブリッド AI プロンプト支援（v3.7.0）**：API キー不要で ChatGPT / Gemini / Claude 無料版を活用可能（コンテキスト自動圧縮＋2 ペイン抽出プレビュー）
- **UART 通信モニター（v3.6.0）**：実機変数のリアルタイム監視（`comm_monitor` / `StaTableMonitorGUI` / `.psblog`）
- ユーザーコード保護（marker 方式）
- Eclipse 統合（独立インストーラ v0.1.2）
- Mermaid 状態図の自動生成

### Q1-3: 対応言語は？

**A**:
- **アプリ UI**：English、简体中文、日本語の 3 言語
- **Windows インストーラ**：English、简体中文、繁體中文、한국어 の 4 言語（OS ロケール自動判定）
- **配布ドキュメント（マニュアル・チュートリアル）**：画像付きの English・简体中文版を完備

---

## 2. インストール・環境

### Q2-1: インストール方法は？

**A**: 以下の 4 通りがあります。

**方法 A: Windows オフラインインストーラ（推奨・v3.7.0 新規）**
1. `StaTable-Setup-v3.7.0-x64.exe` をダウンロードして実行
2. 言語（English / 简体中文 / 繁體中文 / 한국어）と導入モード（一般ユーザー／全ユーザー）を選択
- **Python 不要・完全オフライン・管理者権限なしでも導入可能**（`.statable` 関連付け・スタートメニュー自動登録）

**方法 B: ポータブル ZIP 版**
1. `StaTable-CookingHeater-Package-v3.7.0.zip` をダウンロード・解凍
2. `StaTable\StaTable.exe` をダブルクリック（Python 不要・レジストリ変更なし）

**方法 C: pip インストール**
```
pip install statable
pip install statable[gui]   # GUI 付き
```

**方法 D: Eclipse 統合**
`StaTable-Eclipse-Installer-v0.1.2-win64.zip` をダウンロード

### Q2-2: 対応 OS は？

**A**:
- **Windows 10/11 (x64)** — 完全対応（インストーラ EXE・ポータブル ZIP・pip）
- **Linux (Ubuntu 22.04 / 24.04)** — CI でテスト済み
- **macOS** — 未検証

### Q2-3: Python のバージョンは？

**A**: Python 3.10 〜 3.13 に対応しています（CI で全バージョン検証済み）。Windows インストーラ／ポータブル版では Python の事前導入は不要です。

---

## 3. 技術仕様

### Q3-1: MISRA C のバージョンは？

**A**: MISRA C:2012 に対応しています。
cppcheck の公式 MISRA アドオンで検証済みです。

### Q3-2: 生成される C コードの規格は？

**A**: C99 準拠です。gcc と ARM GCC で構文検証済み、
ARM Cortex-M4 でリンク検証済みです（`comm_monitor` 有効時 `firmware.bin` 39,696 バイト）。

### Q3-3: 対応 MCU は？

**A**:
- **STM32G4（Cortex-M4 + FPU）** ★ 推奨
- STM32G0 / F4 / F7
- GD32 などの国産代替 MCU

### Q3-4: ユーザーコード保護とロール関数編集とは？

**A**: 生成された C コードに手書きのコードを追加しても、再生成時に消えない仕組みです。
`[[STABLE_USER_CODE_START]]` / `[[STABLE_USER_CODE_END]]` マーカーで囲まれた部分が保護されます。
v3.7.0 からは GUI 上の **Role Function Workbench（`Ctrl+Shift+R`）** で処理ブロック分割・ローカル変数自動収集・`gcc`/`clang` 文法チェックまで一貫して編集できます。

### Q3-5: テスト状況は？

**A**:
- **64 テストスイート / 2065+ PASS / 0 FAIL**（7 層生成 C＋ロール関数のコンパイル＆実行 E2E 含む）
- **mypy**: 0 errors
- **CI**: 11 ジョブ green（Python 3.10–3.13 / GCC / ARM Cortex-M4 / MISRA）

---

## 4. ライセンス・価格

### Q4-1: ライセンスは？

**A**: Apache License 2.0 です。
商用利用、改変、配布、再許諾が可能です。

### Q4-2: 価格は？

**A**: 現時点では無償公開しています。
商用ライセンス、OEM、カスタム開発については個別にご相談ください。

### Q4-3: 商用利用は可能？

**A**: はい、可能です。
Apache-2.0 ライセンスのため、商用製品への組み込みも問題ありません。

### Q4-4: サポートは？

**A**: GitHub Issues で受け付けています。
有償サポートについては個別にご相談ください。

---

## 5. 中国・アジア市場関連

### Q5-1: 中国語・英語ドキュメントは？

**A**: すべて GUI スクリーンショット＋デモ動画（`demo.gif`）付きで整備しています（XML 手書き不要）：
- `USERS_MANUAL_zh.md` / `USERS_MANUAL_en.md` — ユーザーマニュアル
- `TUTORIAL_zh.md` / `TUTORIAL_en.md` — ステップバイステップチュートリアル（UART 通信モニター含む）
- `USER_CODE_GUIDE_zh.md` / `USER_CODE_GUIDE_en.md` — ユーザーコード・ロール関数ガイド
- `README_zh-CN.md` / `README.md` — 概要

### Q5-2: 企業内ネットワークやプロキシ環境でもインストールできますか？

**A**: はい。`StaTable-Setup-v3.7.0-x64.exe` は **100% オフライン** で完結し、インストール中に外部通信を一切行いません。管理者権限がない企業 PC でもユーザー領域へ導入可能です。

### Q5-3: Eclipse との統合方法は？

**A**: Eclipse Installer（v0.1.2）を使用します。
Eclipse 4.41 + ARM Cross GCC で動作確認済み、QEMU での検証も可能です。

### Q5-4: ダウンロード速度が遅い場合は？

**A**: GitHub へのアクセスが遅い場合は、PyPI 経由（`pip install statable[gui]`）または GitHub ミラー・プロキシをご利用ください。

---

## 6. 技術サポート

### Q6-1: バグ報告は？

**A**: GitHub Issues にて受け付けています。
https://github.com/akashi-hideki/StaTable/issues

### Q6-2: 機能リクエストは？

**A**: 同上。GitHub Issues でお願いします。

### Q6-3: ドキュメントの誤りは？

**A**: GitHub Issues または Pull Request でお知らせください。

---

## 7. ビジネス関連

### Q7-1: 買収・ライセンスの相談は？

**A**: 個別にご連絡ください。
GitHub プロフィール、または WeChat でご相談ください。

### Q7-2: OEM 契約は可能？

**A**: はい、可能です。条件については個別にご相談ください。

### Q7-3: カスタム開発は？

**A**: 内容により対応可能です。詳細をお知らせください。

---

## 8. よくある誤解

### Q8-1: 「無償 = サポートなし」ですか？

**A**: いいえ。GitHub Issues でのサポートは提供しています。
有償サポートは別途ご相談ください。

### Q8-2: 「個人開発 = 品質が低い」ですか？

**A**: いいえ。StaTable v3.7.0 は：
- 64 テストスイート / 2065+ PASS / 0 FAIL
- mypy 0 errors
- ARM Cortex-M4 リンク検証済み・CI 11 ジョブ green
- インストーラ導入→スモークテスト（19/19 PASS）→アンインストール E2E 検証済み

商用グレードの品質を維持しています。

### Q8-3: 「中国語対応 = 翻訳のみ」ですか？

**A**: いいえ。中国語 UI、簡体字・繁体字対応のオフラインインストーラ、スクリーンショット付き中国語マニュアル／チュートリアルが完全に揃っています。

---

## 9. 連絡先

- **GitHub**: https://github.com/akashi-hideki/StaTable
- **PyPI**: https://pypi.org/project/statable/
- **WeChat**: 個別にご連絡ください
- **Email**: akashi.hideki@gmail.com

---

*本 FAQ は、中国・アジア・グローバル企業および技術者からの問い合わせ対応のために作成されました。*
