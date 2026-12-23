PLUGIN_NAME=	blocky-ui-guru
PLUGIN_VERSION=	26.7
PLUGIN_REVISION=	0.7
PLUGIN_COMMENT=	BlockyUI plugin for OPNsense 26.7
PLUGIN_MAINTAINER=	opnsense@gurupannu.com
PLUGIN_WWW=	https://github.com/GabeDuarteM/blocky-ui

.include "../../Mk/plugins.mk"

package: payload-check

payload-check:
	@test ! -e "${.CURDIR}/src/bin/blocky-ui-freebsd-x64" || (echo "Remove the old bundled binary: src/bin/blocky-ui-freebsd-x64" >&2; exit 1)
	@test -s "${.CURDIR}/src/bin/blocky-ui.yml.sample" || (echo "Missing configuration: src/bin/blocky-ui.yml.sample" >&2; exit 1)
	@test "`/usr/bin/uname -m`" = amd64 || (echo "Build on FreeBSD amd64" >&2; exit 1)
	@test "`/usr/bin/uname -s`" = FreeBSD || (echo "Build on FreeBSD" >&2; exit 1)

.PHONY: payload-check
