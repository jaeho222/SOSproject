const TYPES = [".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".pdf"];
export const ACCEPT = TYPES.join(",");

/** 올리기 전에 알 수 있는 문제. 없으면 빈 문자열. 내용까지 맞는지는 서버가 본다. */
export function fileProblem(file: { name: string; size: number }): string {
  if (!TYPES.some((t) => file.name.toLowerCase().endsWith(t))) return "PNG, JPG, WEBP, HEIC, HEIF 이미지 또는 PDF 파일을 선택해 주세요.";
  if (file.size > 25 * 1024 * 1024) return "파일은 25MB 이하로 업로드해 주세요.";
  return "";
}
