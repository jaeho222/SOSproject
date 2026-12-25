import type { Metadata } from "next";
import Frame from "@/components/Frame";
import { verdictKey } from "@/lib/labels";

export const metadata: Metadata = { title: "판정 기준" };

const VERDICTS = [
  ["위험 후보", "인용한 근거가 모두 맥락 DB 검색 결과에 있는 지적이 하나 이상 있습니다. 승인하려면 사유를 적어야 합니다."],
  ["추가 검토 필요", "지적은 있지만 근거를 확인하지 못했거나, 분석 단계 중 하나가 실패했습니다. 사람이 직접 봐야 합니다."],
  ["특이 위험 미발견", "모든 단계가 끝났고 근거 있는 위험을 찾지 못했습니다. 위험이 없다는 보증은 아닙니다."],
];

// 이름과 담당은 공모전 README의 표를 그대로 옮겼다
const STEPS = [
  ["입력", "파일 형식과 크기를 확인하고 게시일, 채널, 문구를 받습니다.", "이기훈"],
  ["전처리", "PDF를 쪽마다 나누고 크기를 맞춘 뒤 한국어 글자를 읽습니다.", "박소연"],
  ["탐지", "이미지 모델이 전체 점검과 한국 맥락 점검을 따로 합니다. 보이는 것만 적고 위험한지는 판단하지 않습니다. 작은 문양은 원본에서 확대해 다시 봅니다.", "이주호"],
  ["맥락 검색", "표현 사전, 과거 사례, 게시일 앞뒤 기념일에서 근거를 찾습니다.", "전재호"],
  ["판결 · 근거 확인", "판결 모델이 근거를 골라 설명하면, 코드가 그 근거가 정말 검색됐는지 확인합니다. 되돌리기 어려운 채널은 위험도를 한 단계 올립니다.", "장건희"],
  ["결재", "사람이 승인, 반려, 수정 요청 중 하나를 고릅니다. 이력은 추가만 되고 고칠 수 없습니다.", "박소연"],
  ["재생성", "수정 제안을 반영한 이미지를 만들어 다시 검사합니다.", null],
];

export default function GuidePage() {
  return (
    <Frame path="/guide" title="판정 기준" lead="판결은 세 가지입니다. 실패한 분석은 '특이 위험 미발견'으로 끝나지 않습니다.">
      <dl className="approval-panel rows">
        {VERDICTS.map(([name, text]) => (
          <div key={name}>
            <dt><span className={`approval-count is-${verdictKey(name)}`}>{name}</span></dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
      <h2 className="section-title">분석 순서</h2>
      <ol className="approval-panel rows">
        {STEPS.map(([name, text, who], i) => (
          <li key={name}>
            <h3>{i + 1}. {name}</h3>
            <div>
              <p>{text}</p>
              {who && <p className="sub">공모전 담당 {who}</p>}
            </div>
          </li>
        ))}
      </ol>
      <p className="lead">어느 단계가 실패하면 몇 번 더 해 보고, 그래도 안 되면 실패했다고 남깁니다.</p>
    </Frame>
  );
}
