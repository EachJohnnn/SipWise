// AI-generated frontend implementation (entire file).
const shanghai = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
})
export function localTime(instant = new Date()) {
  return shanghai.format(new Date(instant)).replace(' ', 'T')
}
export function shift(day, offset) {
  const d = new Date(day + 'T12:00:00Z')
  d.setUTCDate(d.getUTCDate() + offset)
  return d.toISOString().slice(0, 10)
}
export function monday(day) {
  return shift(day, -((new Date(day + 'T12:00:00Z').getUTCDay() + 6) % 7))
}
export const today = () => localTime().slice(0, 10)
export const tags = value => value.split(/[,，]/).map(s => s.trim()).filter(Boolean)
export const weekday = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
