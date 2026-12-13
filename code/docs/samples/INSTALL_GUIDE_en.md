# StaTable Installation Guide (Windows Portable & Python)

- **Target Version**: StaTable v3.7.0
- **Platform**: Windows 10 / 11 (x64) — Portable ZIP; Windows / Linux — Python package

---

## 1. Choose Your Installation Method

| Method | Best For | Python Required? | Setup Time |
|---|---|---|---|
| **Option A: Portable ZIP (Recommended)** | Firmware engineers & daily GUI design | No | ~2 minutes |
| **Option B: Python Package (`pip`)** | CI/CD automation, CLI, Python SDK | Yes (Python 3.10+) | ~5 minutes |

---

## 2. Option A: Portable ZIP (Recommended)

### 2.1 Requirements
- Windows 10 / 11 (64-bit)
- ~600 MB free disk space after extraction
- *(Optional)* `gcc` or `clang` on `PATH` for full C99 compiler syntax checks in the Role Function Workbench (built-in static C syntax check works even without a compiler)

### 2.2 Step-by-Step Setup
1. **Extract the ZIP archive**:
   - Right-click `StaTable-CookingHeater-Package-v3.7.0.zip` → **Extract All...**
   - Extract to a **pure ASCII path** without spaces or non-ASCII characters:
     - Recommended: `C:\StaTable\`
     - Avoid: `C:\Users\...\OneDrive\...` or paths containing non-ASCII folders
2. **Verify the extracted folder**:
   ```text
   C:\StaTable\StaTable-CookingHeater-Package-v3.7.0\
   ├── README_en.md / README_zh.md
   ├── INSTALL_GUIDE_en.md / INSTALL_GUIDE_zh.md
   ├── StaTable\
   │   ├── StaTable.exe         <- Double-click to launch
   │   └── _internal\           <- Required runtime folder (do not delete or separate)
   ├── samples\                 <- Sample XML & PowerSimBuilder Python files
   ├── output\                  <- Pre-generated 7-layer C source files
   └── docs\                    <- Illustrated Manuals, Tutorials & screenshots
   ```
3. **Launch StaTable**:
   - Double-click `StaTable\StaTable.exe`.
   - If Windows Defender SmartScreen displays a prompt for an unsigned binary, click **More info** → **Run anyway**.
   - First launch takes ~2–3 seconds.

---

## 3. Option B: Python Package (Developer / CLI / SDK)

### 3.1 Install via `pip`
```powershell
# With PySide6 GUI
pip install "statable[gui]"

# Core CLI / code generator only (zero GUI dependencies)
pip install statable
```

### 3.2 Launch
```powershell
# Launch StaTable GUI
python -m statable

# Launch UART Communication Monitor GUI (Simulator or real COM port)
python -m statable_monitor_gui

# Run CLI help
statable-cli --help
```

---

## 4. First-Run Verification Checklist

1. Launch `StaTable.exe` and open **`samples\cooking_heater_controller.xml`** (**File → Open Project...**).
2. Confirm all **7 layer tabs** (`DriverInput`, `DriverOutput`, `MwMicrowave`, `MwOven`, `MwGrill`, `MwSteam`, `Application`), the State Transition Matrix, and the Mermaid diagram display cleanly.
3. Press **`Ctrl+Shift+R`** to open the **Role Function Workbench**, click **Locate C Folder...**, and select the `output\` folder.
4. Click **Validate C** or **Check & Close** to confirm C syntax checking works cleanly.
5. Press **`Ctrl+Shift+A`** to open the **Free-Plan AI Prompt Assistant** and verify prompt generation.

For a full illustrated walkthrough, open **`docs\TUTORIAL_en.md`** and **`docs\USERS_MANUAL_en.md`**.

---

## 5. Troubleshooting

### Q1: Windows Defender blocks `StaTable.exe`
- **Cause**: Community portable builds are not Authenticode-signed.
- **Fix**: Click **More info** → **Run anyway**, or add the extracted folder to Windows Security exclusions.

### Q2: `StaTable.exe` fails to start after moving it
- **Cause**: `StaTable.exe` was copied without its sibling `_internal\` folder.
- **Fix**: Always keep `StaTable.exe` and `_internal\` together inside `StaTable\`. Create a desktop shortcut instead of moving the `.exe`.

### Q3: Missing `VCRUNTIME140.dll`
- **Cause**: Microsoft Visual C++ 2015–2022 Redistributable (x64) is not installed.
- **Fix**: Install `vc_redist.x64.exe` from Microsoft.

### Q4: Blank or black Mermaid diagram pane
- **Cause**: GPU driver conflict with Qt WebEngine.
- **Fix**: Launch from PowerShell with software rendering enabled:
  ```powershell
  $env:QT_OPENGL = "software"
  $env:QTWEBENGINE_CHROMIUM_FLAGS = "--disable-gpu"
  .\StaTable\StaTable.exe
  ```
