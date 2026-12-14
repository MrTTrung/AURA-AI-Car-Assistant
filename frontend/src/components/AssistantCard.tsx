/**
 * Assistant status. The voice pipeline is not implemented yet (roadmap G3), so
 * the state is honestly shown as "not integrated" instead of a fake "Listening".
 */
export function AssistantCard() {
  return (
    <section className="card assistant" aria-labelledby="assistant-title">
      <h2 id="assistant-title" className="card-title">Trợ lý AURA</h2>
      <div className="assistant-state">
        <span className="assistant-orb" aria-hidden="true" />
        <div>
          <p className="assistant-label" data-testid="assistant-state">
            Chưa tích hợp giọng nói
          </p>
          <p className="muted">Wake word, STT/TTS và AI Brain sẽ được bổ sung ở các giai đoạn tiếp theo.</p>
        </div>
      </div>
    </section>
  )
}
