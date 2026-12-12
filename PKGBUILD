# Maintainer: Saeed Badrelden <saeedbadrelden2021@gmail.com>

pkgname=hel-insight
pkgver=2.0.0
pkgrel=1
pkgdesc="Data analysis for students: clean data, draw charts and run statistical tests (English / Arabic)"
arch=('any')
url="https://github.com/helwan-linux/helwan-insight"
license=('MIT')
depends=('python' 'python-pyqt5' 'python-pandas' 'python-numpy' 'python-matplotlib' 'python-scipy' 'python-openpyxl' 'qt5-svg')
optdepends=('python-arabic-reshaper: Arabic text inside charts'
            'python-bidi: Arabic text inside charts'
            'python-xlrd: open old .xls Excel files')
source=("hel-insight.tar.gz::https://github.com/helwan-linux/helwan-insight/archive/refs/heads/main.tar.gz")
sha256sums=('SKIP')

package() {
  cd "$srcdir/helwan-insight-main/helwan-insight"

  install -d "$pkgdir/usr/share/hel-insight"
  cp -r src "$pkgdir/usr/share/hel-insight/"
  find "$pkgdir/usr/share/hel-insight" -name '__pycache__' -prune -exec rm -rf {} +

  install -Dm644 src/logo/helwan-insight_256.png "$pkgdir/usr/share/icons/hicolor/256x256/apps/helwan-insight.png"
  install -Dm644 helwan-insight.desktop "$pkgdir/usr/share/applications/hel-insight.desktop"

  install -d "$pkgdir/usr/bin"
  cat > "$pkgdir/usr/bin/hel-insight" <<'LAUNCHER'
#!/bin/sh
exec python3 /usr/share/hel-insight/src/main.py "$@"
LAUNCHER
  chmod 755 "$pkgdir/usr/bin/hel-insight"
}
