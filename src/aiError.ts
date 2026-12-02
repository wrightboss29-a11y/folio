/** Turn backend analysis failures into useful, user-facing status copy. */
export function displayAIError(error: string | null | undefined): string {
  if (!error) return '';
  if (/^Review not saved:/i.test(error)) return error;
  const legacyFailure = /^Local analysis failed:\s*([^.]*)\./i.exec(error)?.[1]?.trim() || '';
  if (/quote|citation/i.test(legacyFailure)) {
    return 'A generated quote or citation did not match the saved evidence. Folio saved no AI summary. Inspect the linked source before retrying.';
  }
  if (/jsondecode/i.test(legacyFailure)) {
    return 'This older review returned output Folio could not read. The response was not retained, so the exact cause is unknown. Check local AI status and inspect the saved sources before retrying.';
  }
  if (/valueerror/i.test(legacyFailure)) {
    return 'Folio did not accept this older review, but its record did not keep the specific check that failed. No AI summary was saved. Inspect the saved sources before retrying.';
  }
  if (legacyFailure) {
    return 'This older review failed, but its record kept only a generic system error. The exact cause was not retained, and no AI summary was saved. Check local AI status and inspect the saved sources before retrying.';
  }
  if (/Local analysis failed:|No unverified output was published/i.test(error)) {
    return 'Folio could not accept a complete local AI review, so no summary was saved. Retry the review or open the linked source.';
  }
  return error;
}
