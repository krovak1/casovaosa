Name:           casova-osa
Version:        1.2.1
Release:        1%{?dist}
Summary:        Časová osa – historie polohy den po dni
License:        GPL-3.0-or-later AND BSD-2-Clause
URL:            https://github.com/krovak1/casovaosa
Source0:        casova-osa-%{version}.tar.gz
BuildArch:      noarch
Requires:       python3 python3-pyqt6 python3-pyqt6-webengine qt6-qtsvg

%description
Načte export časové osy z telefonu a ukáže ho na mapě OpenStreetMap den po dni,
i s fotkami z OneDrivu, pCloudu nebo z disku, se statistikami a databází uloženou
ve vlastním cloudu.

%prep
%autosetup

%build

%install
bash packaging/install-files.sh %{buildroot}

%files
%{_bindir}/casova-osa
%{_datadir}/casova-osa
%{_datadir}/applications/casova-osa.desktop
%{_datadir}/icons/hicolor/scalable/apps/casova-osa.svg

%post
gtk-update-icon-cache -q %{_datadir}/icons/hicolor 2>/dev/null || :
update-desktop-database -q 2>/dev/null || :

%changelog
* Sat Dec 26 2026 Marek Chromý <marekchromy@seznam.cz> - 1.2.1-1
- Fotky jsou vidět hned po nalezení

* Thu Dec 24 2026 Marek Chromý <marekchromy@seznam.cz> - 1.0.1-1
- Oprava fotek z OneDrivu a pCloudu

* Thu Dec 24 2026 Marek Chromý <marekchromy@seznam.cz> - 1.0.0-1
- První veřejné vydání

* Thu Dec 24 2026 Marek Chromý <marekchromy@seznam.cz> - 0.1.1-1
- Výběr složky databáze v cloudu, WebDAV, opravené rozbalovací nabídky

* Thu Dec 24 2026 Marek Chromý <marekchromy@seznam.cz> - 0.1.0-1
- První verze
