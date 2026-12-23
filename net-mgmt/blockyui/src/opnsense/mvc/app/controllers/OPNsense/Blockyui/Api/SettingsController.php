<?php
namespace OPNsense\Blockyui\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelClass = '\OPNsense\Blockyui\Blockyui';
    protected static $internalModelName = 'blockyui';
}
