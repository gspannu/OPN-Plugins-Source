<script>
    $(function () {
        var formReady = false;
        var busy = false;
        var fileBusy = false;
        var statusGeneration = 0;
        var configViewer = $('#blockyui_config_text');
        var filesBase = '/api/blockyui/files/';
        function syncControls() {
            var locked = busy || fileBusy;
            $('#blockyui_check').prop('disabled', locked);
            $('#blockyui_save').prop('disabled', locked || !formReady);
            $('#blockyui_config_reload, #blockyui_log_refresh, #blockyui_log_clear').prop('disabled', locked);
            $('#service_status_container').toggle(!locked);
        }
        function setFileBusy(value) {
            fileBusy = value;
            syncControls();
        }
        var updateBase = '/api/blockyui/update/';
        function setBusy(value) {
            busy = value;
            syncControls();
        }
        function updateMessage(message, kind) {
            $('#blockyui_update_result').removeClass('hidden alert-info alert-success alert-danger')
                .addClass('alert-' + kind).text(message);
        }
        function showVersion(data) {
            $('#blockyui_version').text(data.installed || (data.binary_present ? 'Unknown / unmanaged' : 'Not installed'));
        }
        function refreshVersion() {
            $.getJSON(updateBase + 'version').done(function (data) {
                if (data.status === 'ok') { showVersion(data); }
                else { $('#blockyui_version').text('Unknown'); }
            }).fail(function () { $('#blockyui_version').text('Unknown'); });
        }
        function pollJob(initial) {
            $.getJSON(updateBase + 'job').done(function (data) {
                if (data.status === 'running') {
                    setBusy(true);
                    updateMessage('Installing ' + data.target + ' from GitHub. The existing service stays running during download.', 'info');
                    window.setTimeout(function () { pollJob(false); }, 2500);
                } else {
                    setBusy(false);
                    refreshVersion();
                    refreshStatus();
                    if (data.status === 'ok' || data.status === 'error') {
                        updateMessage(data.message || 'Update status unavailable.', data.status === 'ok' ? 'success' : 'danger');
                    } else if (!initial) {
                        updateMessage('Update status unavailable; check installed version.', 'danger');
                    }
                }
            }).fail(function () {
                setBusy(true);
                updateMessage('Unable to read update status; retrying.', 'danger');
                window.setTimeout(function () { pollJob(false); }, 5000);
            });
        }
        $('#blockyui_check').on('click', function () {
            if (busy || fileBusy) { return; }
            setBusy(true);
            updateMessage('Checking GitHub releases...', 'info');
            ajaxCall(updateBase + 'check', {}).done(function (data) {
                if (data.status !== 'ok') {
                    updateMessage(data.message || 'Release check failed.', 'danger');
                    setBusy(false);
                    return;
                }
                showVersion(data);
                $('#blockyui_latest').text(data.latest);
                if (!data.available) {
                    updateMessage('No newer supported release is available.', 'success');
                    setBusy(false);
                    return;
                }
                var current = data.installed || (data.binary_present ? 'unmanaged binary' : 'not installed');
                if (!window.confirm('Install Blocky UI ' + data.latest + ' (currently ' + current + ')?\n' +
                        'Download: ' + (data.size / 1000000).toFixed(1) + ' MB. The service may briefly stop. YAML is preserved.')) {
                    updateMessage('Installation cancelled.', 'info');
                    setBusy(false);
                    return;
                }
                ajaxCall(updateBase + 'upgrade', {tag: data.latest, sha256: data.sha256}).done(function (job) {
                    if (job.status === 'running') { pollJob(false); }
                    else { updateMessage(job.message || 'Unable to start upgrade.', 'danger'); setBusy(false); }
                }).fail(function () {
                    updateMessage('Upgrade request failed; checking whether it started.', 'danger');
                    pollJob(false);
                });
            }).fail(function () { updateMessage('GitHub release check failed.', 'danger'); setBusy(false); });
        });

        function sentenceCase(status) {
            var label = String(status || 'unknown').toLowerCase();
            return label.charAt(0).toUpperCase() + label.slice(1);
        }
        function refreshStatus(refreshHeader = true) {
            var generation = ++statusGeneration;
            if (refreshHeader) { updateServiceControlUI('blockyui'); }
            $.getJSON('/api/blockyui/service/status').done(function (data) {
                if (generation !== statusGeneration) { return; }
                $('#blockyui_status').text(sentenceCase(data.status));
            }).fail(function () {
                if (generation !== statusGeneration) { return; }
                $('#blockyui_status').text('Unknown');
            });
        }
        // Native header actions refresh their own controls. Refresh our text status too.
        function isServiceAction(settings) {
            return /^\/api\/blockyui\/service\/(start|stop|restart|reconfigure)\/?$/.test(settings.url);
        }
        $(document).ajaxSend(function (event, xhr, settings) {
            if (isServiceAction(settings)) { ++statusGeneration; }
        }).ajaxComplete(function (event, xhr, settings) {
            if (isServiceAction(settings)) { refreshStatus(false); }
        });
        // Also detect a service stopped from the dashboard or shell.
        window.setInterval(function () { if (!busy && !fileBusy) { refreshStatus(false); } }, 10000);

        mapDataToFormUI({'frm_Blockyui': '/api/blockyui/settings/get'}).done(function () {
            formReady = true;
            syncControls();
            refreshStatus();
        });

        $('#blockyui_save').on('click', function () {
            if (busy || fileBusy) { return; }
            $('#blockyui_result').addClass('hidden');
            saveFormToEndpoint('/api/blockyui/settings/set', 'frm_Blockyui', function () {
                ajaxCall('/api/blockyui/service/reconfigure', {}, function (data) {
                    var success = data && data.status === 'ok';
                    $('#blockyui_result')
                        .removeClass('hidden alert-success alert-danger')
                        .addClass(success ? 'alert-success' : 'alert-danger')
                        .text(success ? 'Settings applied.' :
                            ((data && data.status_msg) || 'Apply failed. Check the backend and service logs.'));
                    refreshStatus();
                });
            });
        });
        $('#blockyui_refresh').on('click', function () { refreshStatus(); refreshVersion(); });
        function decodeContent(data) {
            return new TextDecoder('utf-8', {ignoreBOM: true}).decode(Uint8Array.from(atob(data.content_b64 || ''), function (c) { return c.charCodeAt(0); }));
        }
        function fileMessage(id, message, success) {
            $(id).removeClass('hidden alert-success alert-danger').addClass(success ? 'alert-success' : 'alert-danger').text(message);
        }
        function loadConfig() {
            if (fileBusy) { return; }
            setFileBusy(true);
            $.getJSON(filesBase + 'configget').done(function (data) {
                if (data.status === 'ok') {
                    configViewer.text(decodeContent(data));
                    $('#blockyui_config_result').addClass('hidden');
                } else {
                    fileMessage('#blockyui_config_result', data.message || 'Unable to read YAML.', false);
                }
            }).fail(function () {
                fileMessage('#blockyui_config_result', 'Unable to read YAML. Full administrator access is required.', false);
            }).always(function () { setFileBusy(false); });
        }
        function loadLog() {
            if (fileBusy) { return; }
            setFileBusy(true);
            $.getJSON(filesBase + 'logget').done(function (data) {
                if (data.status === 'ok') {
                    $('#blockyui_log_text').text(decodeContent(data));
                    $('#blockyui_log_info').text(data.size === 0 ? 'Log is empty.' :
                        (data.truncated ? 'Showing the last 256 KiB of ' : 'Showing complete log: ') + data.size + ' bytes.');
                    var log = $('#blockyui_log_text')[0];
                    log.scrollTop = log.scrollHeight;
                } else {
                    fileMessage('#blockyui_log_result', data.message || 'Unable to read log.', false);
                }
            }).fail(function () {
                fileMessage('#blockyui_log_result', 'Unable to read log. Full administrator access is required.', false);
            }).always(function () { setFileBusy(false); });
        }
        $('#blockyui_config_reload').on('click', loadConfig);
        $('#blockyui_log_refresh').on('click', function () {
            $('#blockyui_log_result').addClass('hidden');
            loadLog();
        });
        $('#blockyui_log_clear').on('click', function () {
            if (busy || fileBusy || !window.confirm('Permanently empty the Blocky UI service log?')) { return; }
            setFileBusy(true);
            ajaxCall(filesBase + 'logclear', {}).done(function (data) {
                var ok = data.status === 'ok';
                fileMessage('#blockyui_log_result', data.message || 'Unable to clear log.', ok);
                setFileBusy(false);
                if (ok) { loadLog(); }
            }).fail(function () {
                fileMessage('#blockyui_log_result', 'Log clear request failed.', false);
                setFileBusy(false);
            });
        });
        $('#blockyui_tabs a').on('shown.bs.tab', function () {
            if (this.hash === '#configuration') { loadConfig(); }
            if (this.hash === '#logs') { loadLog(); }
        });
        setBusy(true);
        pollJob(true);
    });
</script>
<style>
    /* Give the checkbox help text the remaining width of this form only. */
    #frm_Blockyui colgroup col:nth-child(2) {
        width: 74% !important;
    }
    #frm_Blockyui colgroup col:nth-child(3) {
        width: 1% !important;
    }
    #blockyui_config_text, #blockyui_log_text {
        display: block;
        box-sizing: border-box;
        width: 100% !important;
        max-width: none !important;
        margin-top: 15px;
        max-height: 65vh;
        min-height: 160px;
        overflow: auto;
    }
    .blockyui-tab-feedback > .alert:not(.hidden) {
        margin-top: 15px;
    }
</style>
<ul class="nav nav-tabs" data-tabs="tabs" id="blockyui_tabs">
    <li class="active"><a data-toggle="tab" href="#general" id="general_tab">{{ lang._('General') }}</a></li>
    <li><a data-toggle="tab" href="#configuration" id="configuration_tab">{{ lang._('Configuration') }}</a></li>
    <li><a data-toggle="tab" href="#logs" id="logs_tab">{{ lang._('Logs') }}</a></li>
</ul>
<div class="tab-content">
<div id="general" class="tab-pane fade in active">
<div class="content-box">
    <div class="col-md-12">
        {{ partial('layout_partials/base_form', ['fields': generalForm, 'id': 'frm_Blockyui']) }}
    </div>
    <div class="col-md-12">
        <button class="btn btn-primary" id="blockyui_save" type="button" disabled>{{ lang._('Save and Apply') }}</button>
    </div>
    <div class="clearfix"></div>
</div>
<br/>
<div class="content-box">
    <div class="col-md-12">
        <h2>{{ lang._('Blocky UI') }}</h2>
        <p>{{ lang._('Service status:') }} <strong id="blockyui_status">{{ lang._('Unknown') }}</strong>
            <button class="btn btn-default btn-xs" id="blockyui_refresh" type="button">{{ lang._('Refresh') }}</button>
        </p>
        <p>{{ lang._('Installed Blocky UI version:') }} <strong id="blockyui_version">{{ lang._('Checking...') }}</strong></p>
        <p>{{ lang._('Latest available version:') }} <strong id="blockyui_latest">{{ lang._('Not checked') }}</strong></p>
        <p><button class="btn btn-default" id="blockyui_check" type="button" disabled>{{ lang._('Check Blocky UI update') }}</button></p>
    </div>
    <div class="clearfix"></div>
</div>
    <div class="blockyui-tab-feedback">
        <div class="alert hidden" id="blockyui_result" role="alert"></div>
        <div class="alert hidden" id="blockyui_update_result" role="alert"></div>
    </div>
</div>
<div id="configuration" class="tab-pane fade">
    <div class="content-box">
        <div class="col-md-12">
            <h2>{{ lang._('Configuration') }}</h2>
            <p><code>/usr/local/bin/blocky-ui.yml</code></p>
            <p>{{ lang._('Read-only view of the active YAML configuration. Edit the file directly on the firewall if changes are needed.') }}</p>
            <pre id="blockyui_config_text" class="blockyui-file-viewer" tabindex="0" aria-label="{{ lang._('YAML configuration') }}" style="white-space: pre;"></pre>
            <p class="help-block">{{ lang._('Full administrator access is required. Reload Configuration to display changes made on disk.') }}</p>
            <button class="btn btn-default" id="blockyui_config_reload" type="button">{{ lang._('Reload Configuration') }}</button>
        </div>
        <div class="clearfix"></div>
    </div>
    <div class="blockyui-tab-feedback">
        <div class="alert hidden" id="blockyui_config_result" role="alert"></div>
    </div>
</div>
<div id="logs" class="tab-pane fade">
    <div class="content-box">
        <div class="col-md-12">
            <h2>{{ lang._('Service Log') }}</h2>
            <p><code>/var/log/blocky-ui.log</code></p>
            <p id="blockyui_log_info" class="help-block"></p>
            <button class="btn btn-default" id="blockyui_log_refresh" type="button"><span class="fa fa-refresh fa-fw"></span> {{ lang._('Refresh') }}</button>
            <button class="btn btn-danger" id="blockyui_log_clear" type="button"><span class="fa fa-trash fa-fw"></span> {{ lang._('Clear Log') }}</button>

            <pre id="blockyui_log_text" class="blockyui-file-viewer" tabindex="0" style="white-space: pre-wrap; overflow-wrap: anywhere;"></pre>
        </div>
        <div class="clearfix"></div>
    </div>
    <div class="blockyui-tab-feedback">
        <div class="alert hidden" id="blockyui_log_result" role="alert"></div>
    </div>
</div>
</div>
