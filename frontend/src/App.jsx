import { useEffect, useMemo, useState } from 'react'
import { api, API_BASE } from './services/api'

const blank = { software_id:'', license_key:'', total_seats:1, used_seats:0, expiration_date:'', comment:'' }

export default function App() {
  const [authenticated, setAuthenticated] = useState(Boolean(localStorage.getItem('token')))
  const [login, setLogin] = useState({ username:'admin', password:'admin' })
  const [section, setSection] = useState('licenses')
  const [software, setSoftware] = useState([])
  const [licenses, setLicenses] = useState([])
  const [stats, setStats] = useState({})
  const [form, setForm] = useState(blank)
  const [admin, setAdmin] = useState({ username:'', password:'' })
  const [ticket, setTicket] = useState({ subject:'', issue:'', priority:'Media' })
  const [message, setMessage] = useState('')
  const [search, setSearch] = useState('')

  const selectedSoftware = software.find(item => String(item.id) === String(form.software_id))
  const filteredLicenses = useMemo(() => {
    const term = search.toLowerCase()
    return licenses.filter(item => `${item.software_name} ${item.category} ${item.comment || ''}`.toLowerCase().includes(term))
  }, [licenses, search])

  async function loadData() {
    const [catalog, licenseRows, dashboard] = await Promise.all([
      api('/software'), api('/licenses'), api('/dashboard')
    ])
    setSoftware(catalog)
    setLicenses(licenseRows)
    setStats(dashboard)
  }

  useEffect(() => {
    if (authenticated) loadData().catch(error => setMessage(error.message))
  }, [authenticated])

  async function handleLogin(event) {
    event.preventDefault()
    try {
      const data = await api('/login', { method:'POST', body:JSON.stringify(login) })
      localStorage.setItem('token', data.token)
      setAuthenticated(true)
      setMessage('')
    } catch (error) { setMessage(error.message) }
  }

  async function saveLicense(event) {
    event.preventDefault()
    try {
      const data = await api('/licenses', { method:'POST', body:JSON.stringify(form) })
      setMessage(data.message)
      setForm(blank)
      await loadData()
    } catch (error) { setMessage(error.message) }
  }

  async function saveAdmin(event) {
    event.preventDefault()
    try {
      const data = await api('/admin/users', { method:'POST', body:JSON.stringify(admin) })
      setMessage(data.message)
      setAdmin({ username:'', password:'' })
    } catch (error) { setMessage(error.message) }
  }

  async function sendTicket(event) {
    event.preventDefault()
    try {
      const data = await api('/support', { method:'POST', body:JSON.stringify(ticket) })
      setMessage(`${data.message}. Ticket #${data.ticket_id}`)
      setTicket({ subject:'', issue:'', priority:'Media' })
    } catch (error) { setMessage(error.message) }
  }

  if (!authenticated) {
    return (
      <main className="login-page">
        <form className="panel login-card" onSubmit={handleLogin}>
          <div className="logo">SL</div>
          <h1>Software License Manager</h1>
          <p>Control de licencias comerciales y soporte técnico.</p>
          <label>Usuario</label>
          <input value={login.username} onChange={e => setLogin({ ...login, username:e.target.value })} />
          <label>Contraseña</label>
          <input type="password" value={login.password} onChange={e => setLogin({ ...login, password:e.target.value })} />
          {message && <div className="alert error">{message}</div>}
          <button>Iniciar sesión</button>
          <small>Credenciales iniciales: admin / admin</small>
        </form>
      </main>
    )
  }

  return (
    <div className="layout">
      <aside>
        <div>
          <div className="brand"><div className="logo small">SL</div><strong>License Manager</strong></div>
          <nav>
            <button className={section === 'licenses' ? 'active' : ''} onClick={() => setSection('licenses')}>Licencias</button>
            <button className={section === 'admin' ? 'active' : ''} onClick={() => setSection('admin')}>Administración</button>
            <button className={section === 'support' ? 'active' : ''} onClick={() => setSection('support')}>Soporte</button>
          </nav>
        </div>
        <button className="logout" onClick={() => { localStorage.removeItem('token'); setAuthenticated(false) }}>Cerrar sesión</button>
      </aside>

      <main className="content">
        <header><div><h1>Gestión de licencias</h1><p>Uso, disponibilidad, expiración y soporte</p></div></header>
        {message && <div className="alert">{message}</div>}

        {section === 'licenses' && <>
          <section className="stats">
            {[['Productos',stats.licenses],['Total',stats.total_seats],['En uso',stats.used_seats],['Disponibles',stats.available_seats],['Vencen pronto',stats.expiring_soon]].map(([label,value]) =>
              <article key={label}><span>{label}</span><strong>{value || 0}</strong></article>
            )}
          </section>

          <section className="main-grid">
            <form className="panel" onSubmit={saveLicense}>
              <h2>Registrar licencia</h2>
              <label>Software comercial</label>
              <select required value={form.software_id} onChange={e => setForm({ ...form, software_id:e.target.value })}>
                <option value="">Seleccione un software</option>
                {software.map(item => <option key={item.id} value={item.id}>{item.name} — {item.category}</option>)}
              </select>

              {selectedSoftware && <div className="preview">
                <img src={`${API_BASE}/software/${selectedSoftware.id}/logo.svg`} alt={selectedSoftware.name} />
                <div><strong>{selectedSoftware.name}</strong><span>{selectedSoftware.category}</span></div>
              </div>}

              <label>Clave o referencia</label>
              <input required placeholder="LIC-2026-0001" value={form.license_key} onChange={e => setForm({ ...form, license_key:e.target.value })} />

              <div className="two-columns">
                <div><label>Total adquiridas</label><input type="number" min="1" value={form.total_seats} onChange={e => setForm({ ...form, total_seats:e.target.value })} /></div>
                <div><label>Actualmente en uso</label><input type="number" min="0" value={form.used_seats} onChange={e => setForm({ ...form, used_seats:e.target.value })} /></div>
              </div>

              <label>Fecha de expiración</label>
              <input type="date" required value={form.expiration_date} onChange={e => setForm({ ...form, expiration_date:e.target.value })} />
              <label>Comentario</label>
              <textarea rows="3" placeholder="Proveedor, contrato, renovación..." value={form.comment} onChange={e => setForm({ ...form, comment:e.target.value })} />
              <button>Guardar licencia</button>
            </form>

            <section className="panel">
              <div className="panel-header"><h2>Licencias registradas</h2><input placeholder="Buscar software..." value={search} onChange={e => setSearch(e.target.value)} /></div>
              <div className="license-list">
                {filteredLicenses.length === 0 && <p>No hay licencias registradas.</p>}
                {filteredLicenses.map(item => <article className="license-card" key={item.id}>
                  <img src={`${API_BASE}/software/${item.software_id}/logo.svg`} alt={item.software_name} />
                  <div className="license-body">
                    <div className="license-title"><div><h3>{item.software_name}</h3><span>{item.category}</span></div><em className={item.days_to_expire <= 30 ? 'warning' : ''}>{item.days_to_expire < 0 ? 'Expirada' : `${item.days_to_expire} días`}</em></div>
                    <div className="seat-grid">
                      <span>Total<strong>{item.total_seats}</strong></span>
                      <span>En uso<strong>{item.used_seats}</strong></span>
                      <span>Disponibles<strong>{item.available_seats}</strong></span>
                      <span>Expira<strong>{item.expiration_date}</strong></span>
                    </div>
                    {item.comment && <p>{item.comment}</p>}
                  </div>
                </article>)}
              </div>
            </section>
          </section>
        </>}

        {section === 'admin' && <section className="panel narrow">
          <h2>Registrar administrador</h2>
          <form onSubmit={saveAdmin}>
            <label>Usuario</label><input value={admin.username} onChange={e => setAdmin({ ...admin, username:e.target.value })} />
            <label>Contraseña</label><input type="password" placeholder="Mínimo 8 caracteres" value={admin.password} onChange={e => setAdmin({ ...admin, password:e.target.value })} />
            <button>Crear administrador</button>
          </form>
        </section>}

        {section === 'support' && <section className="panel narrow">
          <h2>Solicitar técnico de soporte</h2>
          <form onSubmit={sendTicket}>
            <label>Asunto</label><input value={ticket.subject} onChange={e => setTicket({ ...ticket, subject:e.target.value })} />
            <label>Prioridad</label>
            <select value={ticket.priority} onChange={e => setTicket({ ...ticket, priority:e.target.value })}><option>Baja</option><option>Media</option><option>Alta</option><option>Crítica</option></select>
            <label>Descripción del issue</label>
            <textarea rows="8" placeholder="Describa el problema, impacto y mensajes de error..." value={ticket.issue} onChange={e => setTicket({ ...ticket, issue:e.target.value })} />
            <button>Enviar solicitud</button>
          </form>
        </section>}
      </main>
    </div>
  )
}
