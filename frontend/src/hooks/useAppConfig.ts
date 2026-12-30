import { useCallback, useEffect, useState } from 'react';
import {
  getAppConfig,
  subscribeAppConfig,
  updateAppConfig,
  type ZcaeAppConfig,
} from '../lib/appConfig';

export function useAppConfig() {
  const [config, setConfig] = useState<ZcaeAppConfig>(() => getAppConfig());

  useEffect(() => {
    return subscribeAppConfig(setConfig);
  }, []);

  const update = useCallback((patch: Partial<ZcaeAppConfig>) => {
    return updateAppConfig(patch);
  }, []);

  return { config, update };
}
