<?php

/*
 * Copyright (C) 2026 Guru Pannu <opnsense@gurupannu.com>
 * All rights reserved.
 */

namespace OPNsense\BlockyUI\Api;

use OPNsense\Base\ApiMutableServiceControllerBase;

class ServiceController extends ApiMutableServiceControllerBase
{
    protected static $internalServiceClass = '\OPNsense\BlockyUI\General';
    protected static $internalServiceTemplate = 'OPNsense/BlockyUI';
    protected static $internalServiceEnabled = 'enabled';
    protected static $internalServiceName = 'blockyui';
}
