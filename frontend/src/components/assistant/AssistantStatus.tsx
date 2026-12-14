import { ASSISTANT_STATES, type AssistantState } from '../../types/assistant'

interface Props {
  state: AssistantState
}

/** Current assistant state, plus the pipeline states with the current one marked. */
export function AssistantStatus({ state }: Props) {
  const current = ASSISTANT_STATES.find((s) => s.value === state) ?? ASSISTANT_STATES[0]
  return (
    <div className="assistant-status" data-state={current.value}>
      <div className="assistant-state">
        <span className={`assistant-orb orb-${current.value}`} aria-hidden="true" />
        <div role="status" aria-live="polite">
          <p className="assistant-label" data-testid="assistant-page-state">
            {current.label}
          </p>
          <p className="muted">{current.description}</p>
        </div>
      </div>
      <ol className="state-chips" aria-label="Các trạng thái của trợ lý">
        {ASSISTANT_STATES.map((s) => (
          <li
            key={s.value}
            className={s.value === current.value ? 'state-chip current' : 'state-chip'}
            aria-current={s.value === current.value ? 'step' : undefined}
          >
            {s.label}
          </li>
        ))}
      </ol>
    </div>
  )
}
