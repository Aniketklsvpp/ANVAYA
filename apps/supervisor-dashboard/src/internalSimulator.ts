export function isInternalSimulatorEnabled(options?: {
  isProduction?: boolean;
  configuredValue?: string;
}): boolean {
  const isProduction = options?.isProduction ?? import.meta.env.PROD;
  if (isProduction) {
    return false;
  }

  const configured = (
    options?.configuredValue ??
    import.meta.env.VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR ??
    ""
  )
    .trim()
    .toLowerCase();

  return configured !== "false";
}
