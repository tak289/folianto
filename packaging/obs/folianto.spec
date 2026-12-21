#
# spec file for package folianto (openSUSE Build Service)
#
# Folianto bundles its Python runtime and dependencies, which an OBS build cannot download.
# The source is therefore the installed file tree that the release workflow builds and attaches
# to each GitHub release (folianto-VERSION-linux-x86_64.tar.gz, see packaging/build.sh).
# On OBS, the source services in _service set Version and download Source0 and Source1 for each
# release.
#
# SPDX-License-Identifier: AGPL-3.0-or-later

%global debug_package %{nil}
# The bundled runtime brings its own libraries; do not derive dependencies from it.
%global __requires_exclude_from ^/usr/lib/folianto/.*$
%global __provides_exclude_from ^/usr/lib/folianto/.*$
%global __brp_strip %{nil}
%global __brp_python_bytecompile %{nil}
%global __brp_mangle_shebangs %{nil}

Name:           folianto
Version:        0.9.0
Release:        0
Summary:        Self-hosted web library server for documents
License:        AGPL-3.0-or-later
URL:            https://github.com/tak289/folianto
Source0:        %{url}/releases/download/v%{version}/%{name}-%{version}-linux-x86_64.tar.gz
# rpmlint filters for the bundled runtime (openSUSE); fetched by download_files on OBS.
Source1:        https://raw.githubusercontent.com/tak289/folianto/v%{version}/packaging/obs/%{name}-rpmlintrc
ExclusiveArch:  x86_64
BuildRequires:  systemd-rpm-macros
Requires:       glibc >= 2.28
%if 0%{?suse_version}
Requires(pre):  shadow
Recommends:     postgresql-server >= 16
Recommends:     postgresql
Recommends:     tesseract-ocr
Recommends:     tesseract-ocr-traineddata-german
%else
Requires(pre):  shadow-utils
Recommends:     postgresql-server >= 16
Recommends:     postgresql
Recommends:     tesseract
Recommends:     tesseract-langpack-deu
%endif
# Folianto serves HTTP and HTTPS itself; a web server in front is optional (reverse proxy,
# authentication in the web server, see docs/architecture.md).
Suggests:       (nginx or apache2 or httpd)

%description
Folianto indexes PDF documents from folders, makes them searchable with full-text search
and serves them in the browser with per-library access control. Library folders are only
read; extracted text is stored in PostgreSQL. All features are available through a versioned
HTTP API, and an MCP server lets AI agents search and read the documents.

%prep
%setup -q -c

%build

%install
cp -a . %{buildroot}/

%pre
getent group folianto >/dev/null || groupadd --system folianto
getent passwd folianto >/dev/null || useradd --system --gid folianto \
    --home-dir /var/lib/folianto --shell /sbin/nologin \
    --comment "Folianto document library server" folianto
%if 0%{?suse_version}
%service_add_pre folianto.service folianto-worker.service
%endif
exit 0

%post
systemd-tmpfiles --create folianto.conf >/dev/null 2>&1 || :
%if 0%{?suse_version}
%service_add_post folianto.service folianto-worker.service
%else
%systemd_post folianto.service folianto-worker.service
%endif

%preun
%if 0%{?suse_version}
%service_del_preun folianto.service folianto-worker.service
%else
%systemd_preun folianto.service folianto-worker.service
%endif

%postun
%if 0%{?suse_version}
%service_del_postun folianto.service folianto-worker.service
%else
%systemd_postun_with_restart folianto.service folianto-worker.service
%endif

%files
%license /usr/share/licenses/folianto
%doc /usr/share/doc/folianto
%dir %{_sysconfdir}/folianto
%attr(0600,root,root) %config(noreplace) %{_sysconfdir}/folianto/folianto.env
%{_bindir}/folianto
/usr/lib/folianto
%{_datadir}/folianto
%{_unitdir}/folianto.service
%{_unitdir}/folianto-worker.service
%{_sysusersdir}/folianto.conf
%{_tmpfilesdir}/folianto.conf
%{_mandir}/man1/folianto.1*

%changelog
