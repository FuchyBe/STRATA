@echo off
REM Local build of STRATA (Python 3.12 x64 required)
python -m pip install -r requirements-build.txt || exit /b 1
python -m pytest -q tests || exit /b 1
pyinstaller --noconfirm --clean --onedir --windowed --name STRATA --icon web\icon.ico ^
  --add-data "web;web" --add-data "data;data" --add-data "licenses;licenses" --add-data "LICENSE;." ^
  --collect-data pyproj --collect-submodules strata strata_main.py || exit /b 1
where iscc >nul 2>nul && iscc installer\strata.iss
echo.
echo STRATA is in dist\STRATA\STRATA.exe (installer: dist\STRATA_setup.exe if Inno Setup is installed)
