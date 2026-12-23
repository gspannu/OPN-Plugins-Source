<?php
namespace OPNsense\Blockyui\Api;

use OPNsense\Base\ApiMutableServiceControllerBase;

class ServiceController extends ApiMutableServiceControllerBase
{
    protected static $internalServiceClass = '\OPNsense\Blockyui\Blockyui';
    protected static $internalServiceName = 'blockyui';
    protected static $internalServiceTemplate = 'OPNsense/Blockyui';
    protected static $internalServiceEnabled = 'general.enabled';
}
