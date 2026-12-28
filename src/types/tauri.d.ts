export {};

declare global {
  interface Window {
    /** Debug-only DXF path injection used by Windows E2E tests; absent from production builds. */
    __LASERCALC_E2E__?: {
      consumeDxfPath?: () => string | null;
    };
    __TAURI__?: {
      core?: {
        invoke(
          command: string,
          args?: Record<string, unknown>,
        ): Promise<unknown>;
      };
    };
  }
}
