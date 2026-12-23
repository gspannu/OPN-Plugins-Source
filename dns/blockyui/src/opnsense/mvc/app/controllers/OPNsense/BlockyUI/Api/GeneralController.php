<?php

/*
 * Copyright (C) 2026 Guru Pannu <opnsense@gurupannu.com>
 * All rights reserved.
 */

namespace OPNsense\BlockyUI\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class GeneralController extends ApiMutableModelControllerBase
{
    protected static $internalModelClass = '\OPNsense\BlockyUI\General';
    protected static $internalModelName = 'general';
}
