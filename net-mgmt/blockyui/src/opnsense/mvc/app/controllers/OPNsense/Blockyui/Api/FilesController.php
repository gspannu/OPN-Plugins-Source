<?php
namespace OPNsense\Blockyui\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class FilesController extends ApiControllerBase
{
    private function callBackend($action, $params = [])
    {
        $this->response->setHeader('Cache-Control', 'no-store');
        try {
            $result = json_decode((new Backend())->configdpRun('blockyui ' . $action, $params), true);
            if (is_array($result) && isset($result['status'])) {
                // OPNsense escapes strings in browser API responses. Base64 preserves raw text.
                if (isset($result['content']) && is_string($result['content'])) {
                    $result['content_b64'] = base64_encode($result['content']);
                    unset($result['content']);
                }
                return $result;
            }
        } catch (\Exception $e) {
            // Never include potentially sensitive backend output in error messages.
        }
        return ['status' => 'error', 'message' => 'File backend did not return a valid response.'];
    }

    public function configGetAction()
    {
        $this->throwNotFullAdmin();
        return $this->callBackend('configget');
    }

    public function logGetAction()
    {
        $this->throwNotFullAdmin();
        return $this->callBackend('logget');
    }

    public function logClearAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => 'POST required'];
        }
        $this->throwReadOnly();
        $this->throwNotFullAdmin();
        return $this->callBackend('logclear');
    }
}
