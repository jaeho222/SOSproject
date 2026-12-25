import type { Metadata } from "next";

export const metadata: Metadata = { title: "판정 기준" };

const VERDICTS = [
  ["위험 후보", "인용한 근거가 모두 맥락 DB 검색 결과에 있는 지적이 하나 이상 있어요. 승인하려면 이유를 적어야 해요."],
  ["추가 검토 필요", "지적은 있지만 근거를 확인하지 못했거나, 검수 단계 중 하나가 실패했어요. 사람이 직접 봐야 해요."],
  ["특이 위험 미발견", "모든 단계가 끝났고 근거 있는 위험을 찾지 못했어요. 위험이 없다는 보증은 아니에요."],
];

// 이름과 담당은 공모전 README의 표를 그대로 옮겼다
const STEPS = [
  ["입력", "파일 형식과 크기를 확인하고 게시일, 채널, 문구를 받아요.", "이기훈"],
  ["전처리", "PDF를 쪽마다 나누고 크기를 맞춘 뒤 한국어 글자를 읽어요.", "박소연"],
  ["탐지", "이미지 모델이 전체 점검과 한국 맥락 점검을 따로 해요. 보이는 것만 적고 위험한지는 판단하지 않아요. 작은 문양은 원본에서 확대해 다시 봐요.", "이주호"],
  ["맥락 검색", "표현 사전, 과거 사례, 게시일 앞뒤 기념일에서 근거를 찾아요.", "전재호"],
  ["판결과 근거 확인", "판결 모델이 근거를 골라 설명하면, 코드가 그 근거가 정말 검색됐는지 확인해요. 되돌리기 어려운 채널은 위험도를 한 단계 올려요.", "장건희"],
  ["결재", "사람이 승인, 반려, 수정 요청 가운데 하나를 골라요. 이력은 추가만 되고 고칠 수 없어요.", "박소연"],
  ["재생성", "수정 제안을 반영한 이미지를 만들어 다시 검수해요.", null],
];

export default function GuidePage() {
  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      <h1 className="text-[26px] font-bold">판정 기준</h1>
      <dl className="sheet mt-4 divide-y divide-line">
        {VERDICTS.map(([name, text]) => (
          <div key={name} className="grid gap-x-6 p-4 md:grid-cols-[12rem_1fr]">
            <dt className={`text-lg font-bold ${name === "위험 후보" ? "text-pen" : ""}`}>{name}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>

      <h2 className="mt-8 text-xl font-bold">문서 위의 표시</h2>
      <div className="sheet mt-3 grid gap-5 p-4 sm:grid-cols-3">
        <p className="flex items-center gap-3">
          <span className="h-9 w-14 shrink-0 border-[3px] border-pen" /> 근거가 확인된 위험
        </p>
        <p className="flex items-center gap-3">
          <span className="h-9 w-14 shrink-0 border-[3px] border-dashed border-pen" /> 사람이 확인할 부분
        </p>
        <p className="flex items-center gap-3">
          <span className="stamp shrink-0">승인</span> 사람이 내린 결정
        </p>
      </div>

      <h2 className="mt-8 text-xl font-bold">검수 순서</h2>
      <ol className="sheet mt-3 divide-y divide-line">
        {STEPS.map(([name, text, who], i) => (
          <li key={name} className="grid gap-x-6 gap-y-1 p-4 md:grid-cols-[12rem_1fr_9rem]">
            <b>
              {i + 1}. {name}
            </b>
            <span>{text}</span>
            <span className="text-[14px] text-mute">{who && `공모전 담당 ${who}`}</span>
          </li>
        ))}
      </ol>
      <p className="mt-3 max-w-[46rem] text-mute">
        어느 단계가 실패하면 몇 번 더 해 보고, 그래도 안 되면 실패했다고 남겨요. 실패한 검수가 &lsquo;특이 위험 미발견&rsquo;으로 끝나는 일은 없어요.
      </p>
    </main>
  );
}
