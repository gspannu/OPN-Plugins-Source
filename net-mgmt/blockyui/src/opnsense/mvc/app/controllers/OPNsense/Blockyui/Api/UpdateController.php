<?php
namespace OPNsense\Blockyui\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class UpdateController extends ApiControllerBase
{
    private function callBackend($action, $params = [])
    {
        try {
            $result = json_decode((new Backend())->configdpRun('blockyui ' . $action, $params), true);
            if (is_array($result) && isset($result['status'])) {
                return $result;
            }
        } catch (\Exception $e) {
            // Backend transport errors are not successful updates.
        }
        return ['status' => 'error', 'message' => 'Blocky UI backend did not return a valid response.'];
    }

    public function versionAction()
    {
        return $this->callBackend('version');
    }

    public function checkAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => 'POST required'];
        }
        return $this->callBackend('checkupdate');
    }

    public function upgradeAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => 'POST required'];
        }
        $this->throwReadOnly();
        $this->throwNotFullAdmin();
        $tag = $this->request->getPost('tag');
        $digest = $this->request->getPost('sha256');
        if (!is_string($tag) || !is_string($digest) ||
            !preg_match('/\Av?[0-9]+\.[0-9]+\.[0-9]+\z/', $tag) ||
            !preg_match('/\A[0-9a-f]{64}\z/', $digest)) {
            return ['status' => 'error', 'message' => 'Invalid release confirmation'];
        }
        return $this->callBackend('upgrade', [$tag, $digest]);
    }

    public function jobAction()
    {
        return $this->callBackend('updatejob');
    }
}
