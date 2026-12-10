export async function loadInternalSimulator() {
  const module = await import("./PatientReceptionist");
  return { default: module.PatientReceptionist };
}
