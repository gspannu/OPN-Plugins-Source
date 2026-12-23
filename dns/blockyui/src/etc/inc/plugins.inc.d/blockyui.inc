<?php

/*
 * Copyright (C) 2026 Guru Pannu <opnsense@gurupannu.com>
 * All rights reserved.
 *
 */

function blockyui_services()
{
    global $config;

    $services = array();

    if (isset($config['OPNsense']['blockyui']['general']['enabled']) && $config['OPNsense']['blockyui']['general']['enabled'] == 1  && $config['OPNsense']['blockyui']['general']['primarydns'] == 1) {
        $services[] = array(
            'dns_ports' => ['53'],
            'description' => gettext('Blocky UI'),
            'configd' => array(
                'restart' => array('blockyui restart'),
                'start' => array('blockyui start'),
                'stop' => array('blockyui stop'),
            ),
            'name' => 'blockyui',
            'pidfile' => '/var/run/blockyui.pid',
        );
    }
    elseif (isset($config['OPNsense']['blockyui']['general']['enabled']) && $config['OPNsense']['blockyui']['general']['enabled'] == 1  && $config['OPNsense']['blockyui']['general']['primarydns'] == 0) {
        $services[] = array(
            'description' => gettext('Blocky UI'),
            'configd' => array(
                'restart' => array('blockyui restart'),
                'start' => array('blockyui start'),
                'stop' => array('blockyui stop'),
            ),
            'name' => 'blockyui',
            'pidfile' => '/var/run/blockyui.pid',
        );
    }  

    return $services;
}
