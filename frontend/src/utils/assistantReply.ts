/**
 * Reply used while the AI Brain is not integrated (approved, Task 10 decision 3):
 * AURA repeats what it received and says plainly that it did not understand or do
 * anything. It never pretends to have understood or executed a command.
 */
const QUOTE_MAX = 120

export function normalizeCommand(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

export function replyWithoutBrain(command: string): string {
  const quoted = command.length > QUOTE_MAX ? `${command.slice(0, QUOTE_MAX)}…` : command
  return (
    `Mình đã nhận: “${quoted}”. Mình chưa hiểu được lệnh này vì AI Brain chưa được tích hợp, ` +
    'nên chưa thực hiện thao tác nào.'
  )
}
