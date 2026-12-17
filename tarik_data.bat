@echo off
setlocal
cd /d "%~dp0"
REM --- Aktifkan Anaconda bila python belum dikenali di CMD ---
where python >nul 2>nul
if errorlevel 1 (
  for %%A in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%ProgramData%\anaconda3" "%ProgramData%\Anaconda3" "%LOCALAPPDATA%\anaconda3") do (
    if exist "%%~A\Scripts\activate.bat" (
      call "%%~A\Scripts\activate.bat" "%%~A"
      goto :siap
    )
  )
  echo Python/Anaconda tidak ditemukan. Jalankan dari Anaconda Prompt, atau tambahkan Python ke PATH.
  if not exist output mkdir output
  echo %date% %time% - Python/Anaconda tidak ditemukan dari %~nx0> output\log_CMD_GALAT_python.txt
  pause
  exit /b 1
)
:siap
if not exist output mkdir output
python -c "import pandas, numpy, plotly, yaml, requests" 2>nul
if errorlevel 1 (
  echo ==================================================================
  echo  Memeriksa dan memasang pustaka Python - sekali saja.
  echo  Mohon tunggu beberapa menit dan JANGAN tutup jendela ini.
  echo ==================================================================
  python cek_pustaka.py
  if errorlevel 1 (
    echo Pustaka belum siap. Rincian: output\log_cek_pustaka.txt
    pause
    exit /b 1
  )
)
REM Tarik ulang data TE + bangkitkan HTML tanpa membuka browser (cocok untuk Task Scheduler)
if not exist output mkdir output
python scripts\tarik_data.py > output\log_tarik_data.txt 2>&1
python buat_dashboard.py --tanpa-buka
