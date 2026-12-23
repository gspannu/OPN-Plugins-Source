<?php
function blockyui_services()
{
    $model = new \OPNsense\Blockyui\Blockyui();
    if ((string)$model->general->enabled !== '1') {
        return [];
    }
    return [[
        'name' => 'blocky_ui',
        'description' => gettext('Blocky UI'),
        'pidfile' => '/var/run/blocky_ui.pid',
        'configd' => [
            'start' => ['blockyui start'],
            'stop' => ['blockyui stop'],
            'restart' => ['blockyui restart'],
        ],
    ]];
}
