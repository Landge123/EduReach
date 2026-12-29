import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  AlertCircle, Plus, RefreshCw, Search, Users, UserPlus, FileUp,
  List, Trash2, Edit3, X, CheckCircle2, ShieldCheck
} from 'lucide-react'
import { api, getApiError } from '../lib/api'
import ContactImportModal from '../components/ContactImportModal'
import WhatsAppOptIn from '../components/WhatsAppOptIn'

interface Contact {
  id: string
  full_name: string | null
  phone_number: string | null
  email: string | null
  is_active: boolean
  created_at: string
}

interface ContactList {
  id: string
  name: string
  description: string | null
  created_at: string
}

function rows<T>(value: unknown): T[] {
  if (Array.isArray(value)) return value as T[]
  if (value && typeof value === 'object') {
    const object = value as Record<string, unknown>
    for (const key of ['items', 'results', 'data', 'records']) {
      if (Array.isArray(object[key])) return object[key] as T[]
    }
  }
  return []
}

interface ConsentChannel {
  id: string
  name: string
  is_active: boolean
}

interface Grant {
  channel_id: string
  status: string
  revoked_at: string | null
  source: string
  evidence_reference: string | null
}

function ConsentDialog({ contact, close }: { contact: Contact; close: (notice?: string) => void }) {
  const [channels, setChannels] = useState<ConsentChannel[]>([])
  const [grants, setGrants] = useState<Grant[]>([])
  const [channelId, setChannelId] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const config = { signal: controller.signal }
    Promise.all([
      api.get<ConsentChannel[]>('/api/v1/channels/', config),
      api.get<Grant[]>('/api/v1/consents/contact/' + contact.id, config),
    ]).then(([available, records]) => {
      setChannels(available.data)
      setGrants(records.data)
    }).catch(err => {
      if (!controller.signal.aborted) setError(getApiError(err))
    })
    return () => controller.abort()
  }, [contact.id])

  const channel = channels.find(item => item.id === channelId)
  const grant = grants.find(item => item.channel_id === channelId &&
    item.status === 'granted' && !item.revoked_at &&
    !['user_attested_import', 'user_attested_contact_entry'].includes(item.source))

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!channel || busy) return
    setBusy(true)
    setError('')
    try {
      if (grant) {
        await api.post('/api/v1/consents/contact/' + contact.id + '/channel/' + channel.id + '/revoke')
      } else {
        await api.post('/api/v1/consents/', {
          contact_id: contact.id, channel_id: channel.id, source: 'workspace_confirmed_opt_in',
          evidence_reference: 'contact:' + contact.id,
        })
      }
      close(grant ? 'Consent revoked.' : 'Consent recorded.')
    } catch (err) {
      setError(getApiError(err))
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop">
      <section className="module-modal" role="dialog" aria-modal="true" aria-label="Channel consent">
        <div className="module-modal-heading">
          <div><span className="eyebrow">CHANNEL CONSENT</span><h2>{contact.full_name || contact.phone_number}</h2></div>
          <button className="modal-close" aria-label="Close" disabled={busy} onClick={() => close()}><X size={19} /></button>
        </div>
        <form className="module-form" onSubmit={submit}>
          <label>Channel
            <select required disabled={busy} value={channelId} onChange={event => {
              setChannelId(event.target.value)
              setError('')
            }}>
              <option value="">Select a channel</option>
              {channels.map(item => <option key={item.id} value={item.id}>{item.name}{item.is_active ? '' : ' (inactive)'}</option>)}
            </select>
          </label>
          {grant ? <p>Consent recorded via {grant.source}. {grant.evidence_reference}</p> : channel && (
            <>
              <p className="form-hint">Only record consent if this person explicitly opted in to messages from this channel.</p>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <div className="modal-actions">
            <button type="button" className="secondary-button" disabled={busy} onClick={() => close()}>Cancel</button>
            <button className="primary-button" disabled={busy || !channel ||
              (!grant && (!channel.is_active || !contact.is_active))}>
              {grant ? 'Revoke consent' : 'Record consent'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}

function MemberPicker({ contacts, list, close, added }: {
  contacts: Contact[]
  list: ContactList
  close: () => void
  added: (count: number) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(() => new Set<string>())
  const [limit, setLimit] = useState(50)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    return () => el.close()
  }, [])
  const matches = useMemo(() => {
    const term = query.trim().toLowerCase()
    return contacts.filter(c => [c.full_name, c.phone_number, c.email].some(
      value => !term || value?.toLowerCase().includes(term),
    ))
  }, [contacts, query])
  const all = matches.length > 0 && matches.every(c => selected.has(c.id))

  function toggle(items: Contact[], include: boolean) {
    const next = new Set(selected)
    for (const item of items) {
      if (include) next.add(item.id)
      else next.delete(item.id)
    }
    setSelected(next)
    setError('')
  }

  async function save() {
    if (!selected.size || busy || selected.size > 10000) return
    setBusy(true)
    try {
      const result = await api.post('/api/v1/contact-lists/' + list.id + '/contacts/bulk',
        { contact_ids: Array.from(selected) }, { timeout: 90000 })
      added(result.data.added)
    } catch (err) {
      setError(getApiError(err))
      setBusy(false)
    }
  }

  return (
    <dialog ref={dialog} className="module-modal member-picker" aria-labelledby="picker-title"
      onCancel={event => { event.preventDefault(); if (!busy) close() }}>
      <div className="module-modal-heading">
        <div><span className="eyebrow">CONTACT LIST</span><h2 id="picker-title">Add contacts to {list.name}</h2></div>
        <button className="modal-close" disabled={busy} aria-label="Close" onClick={close}><X size={18}/></button>
      </div>
      <input type="search" className="picker-search" aria-label="Search available contacts"
        placeholder="Search by name, phone or email" value={query}
        onChange={e => { setQuery(e.target.value); setLimit(50) }} />
      <div className="picker-controls">
        <label><input type="checkbox" checked={all} disabled={busy || !matches.length}
          onChange={e => toggle(matches, e.target.checked)} />
          {query.trim() ? 'Select all matches' : 'Select all'} ({matches.length})</label>
        <button type="button" disabled={busy || !selected.size} onClick={() => toggle(contacts, false)}>Clear selection</button>
      </div>
      <div className="picker-results">
        {!matches.length && <p>{contacts.length ? 'No matching contacts.' : 'All active contacts are already in this list.'}</p>}
        {matches.slice(0, limit).map(c => (
          <label key={c.id}>
            <input type="checkbox" checked={selected.has(c.id)} disabled={busy}
              onChange={e => toggle([c], e.target.checked)} />
            <span>{c.full_name || c.phone_number || c.email}
              <small>{[c.full_name && c.phone_number, (c.full_name || c.phone_number) && c.email].filter(Boolean).join(' / ')}</small>
            </span>
          </label>
        ))}
        {matches.length > limit && <button className="secondary-button" onClick={() => setLimit(limit + 50)}>Show more</button>}
      </div>
      {error && <p role="alert" className="error-banner">{error}</p>}
      {selected.size > 10000 && <p role="alert">Select up to 10,000 contacts at once. Use search to narrow the selection.</p>}
      <div className="modal-actions">
        <button disabled={busy} className="secondary-button" onClick={close}>Cancel</button>
        <button disabled={busy || !selected.size || selected.size > 10000} className="primary-button" onClick={() => void save()}>
          {busy ? 'Adding...' : 'Add ' + selected.size + ' to list'}
        </button>
      </div>
    </dialog>
  )
}

export default function ContactsPage() {
  const [optIn, setOptIn] = useState('')
  const [consentContact, setConsentContact] = useState<Contact | null>(null)
  const [contacts, setContacts] = useState<Contact[]>([])
  const [lists, setLists] = useState<ContactList[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [activeList, setActiveList] = useState('')
  const [showContactForm, setShowContactForm] = useState(false)
  const [showListForm, setShowListForm] = useState(false)
  const [showImportModal, setShowImportModal] = useState(false)
  const [editing, setEditing] = useState<Contact | null>(null)
  const [picker, setPicker] = useState(false)
  const [loadedList, setLoadedList] = useState('')
  const request = useRef(0)
  const [memberIds, setMemberIds] = useState<string[]>([])

  const [contactForm, setContactForm] = useState({
    full_name: '', phone_number: '', email: '',
  })
  const [listForm, setListForm] = useState({
    name: '', description: '',
  })

  function loadData() {
    return Promise.all([
      (async () => {
        const result: Contact[] = []
        const pageSize = 100
        let skip = 0

        while (true) {
          const response = await api.get('/api/v1/contacts/', {
            params: { skip, limit: pageSize },
          })
          const page = rows<Contact>(response.data)
          result.push(...page)

          if (page.length < pageSize) break
          skip += page.length
        }

        return result
      })(),
      api.get('/api/v1/contact-lists/'),
    ])
      .then(([allContacts, listResponse]) => {
        setContacts(allContacts)
        setLists(rows<ContactList>(listResponse.data))
      })
      .catch((err) => setError(getApiError(err)))
      .finally(() => setLoading(false))
  }

  function refreshData() {
    setLoading(true)
    setError('')
    return loadData()
  }

  useEffect(() => {
    void loadData()
  }, [])

  async function loadMembers(listId: string) {
    const ticket = ++request.current
    setLoadedList('')
    setActiveList(listId)
    setMemberIds([])
    if (!listId) return
    try {
      const response = await api.get(
        `/api/v1/contact-lists/${listId}/contacts`,
      )
      if (ticket !== request.current) return
      setLoadedList(listId)
      const members = rows<Record<string, unknown>>(response.data)
      setMemberIds(members.map((item) => String(item.id || item.contact_id || '')))
    } catch (err) {
      setError(getApiError(err))
    }
  }

  const memberSet = useMemo(() => new Set(memberIds), [memberIds])
  const visibleContacts = useMemo(() => {
    const term = search.trim().toLowerCase()
    return contacts.filter((contact) => {
      const matchesSearch = !term || [
        contact.full_name, contact.phone_number, contact.email,
      ].some((value) => String(value || '').toLowerCase().includes(term))
      const matchesList = !activeList || memberSet.has(contact.id)
      return matchesSearch && matchesList
    })
  }, [contacts, search, activeList, memberSet])

  function openCreateContact() {
    setEditing(null)
    setOptIn('loading')
    setContactForm({ full_name: '', phone_number: '', email: '' })
    setShowContactForm(true)
  }

  function openEditContact(contact: Contact) {
    setEditing(contact)
    setContactForm({
      full_name: contact.full_name || '',
      phone_number: contact.phone_number || '',
      email: contact.email || '',
    })
    setShowContactForm(true)
  }

  async function saveContact(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const payload = {
        full_name: contactForm.full_name.trim() || null,
        phone_number: contactForm.phone_number.trim() || null,
        email: contactForm.email.trim() || null,
      }
      if (editing) {
        await api.patch(`/api/v1/contacts/${editing.id}`, payload)
        setNotice('Contact updated successfully.')
      } else {
        await api.post('/api/v1/contacts/', { ...payload, whatsapp_opt_in_channel_id: payload.phone_number ? optIn || null : null })
        setNotice('Contact created successfully.')
      }
      setShowContactForm(false)
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function toggleContact(contact: Contact) {
    setError('')
    try {
      await api.patch(`/api/v1/contacts/${contact.id}`, {
        is_active: !contact.is_active,
      })
      setNotice(`Contact ${contact.is_active ? 'deactivated' : 'activated'}.`)
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    }
  }

  async function deleteContact(contact: Contact) {
    if (!window.confirm(`Delete ${contact.full_name || contact.phone_number || 'this contact'}?`)) return
    setError('')
    try {
      await api.delete(`/api/v1/contacts/${contact.id}`)
      setNotice('Contact deleted.')
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    }
  }

  async function createList(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await api.post('/api/v1/contact-lists/', {
        name: listForm.name.trim(),
        description: listForm.description.trim() || null,
      })
      setListForm({ name: '', description: '' })
      setShowListForm(false)
      setNotice('Contact list created successfully.')
      await refreshData()
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSaving(false)
    }
  }

  async function removeFromList(contact: Contact) {
    if (!activeList) return
    if (!window.confirm('Remove this contact from the selected list?')) return
    try {
      await api.delete(
        `/api/v1/contact-lists/${activeList}/contacts/${contact.id}`,
      )
      setNotice('Contact removed from list.')
      await loadMembers(activeList)
    } catch (err) {
      setError(getApiError(err))
    }
  }

  return (
    <div className="module-page">
      <div className="page-heading">
        <div>
          <span className="eyebrow">AUDIENCE MANAGEMENT</span>
          <h1>Contacts</h1>
          <p>Manage your audience and organize contacts into targeted lists.</p>
        </div>
        <div className="module-actions">
          <button className="secondary-button" onClick={() => void refreshData()} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          <button className="secondary-button" onClick={() => setShowImportModal(true)}>
            <FileUp size={16} /> Import contacts
          </button>
          <button className="primary-button" onClick={openCreateContact}>
            <Plus size={16} /> Add contact
          </button>
        </div>
      </div>

      {error && <div className="error-banner"><AlertCircle size={17} />{error}</div>}
      {notice && <div className="success-banner"><CheckCircle2 size={17} />{notice}</div>}

      <div className="contact-summary-grid">
        <div className="metric-card">
          <div className="metric-top"><span>Total contacts</span><Users size={19} /></div>
          <div className="metric-value">{contacts.length.toLocaleString('en-IN')}</div>
          <div className="metric-detail">Contacts in your workspace</div>
        </div>
        <div className="metric-card">
          <div className="metric-top"><span>Active contacts</span><CheckCircle2 size={19} /></div>
          <div className="metric-value">{contacts.filter(c => c.is_active).length.toLocaleString('en-IN')}</div>
          <div className="metric-detail">Available for campaign eligibility checks</div>
        </div>
        <div className="metric-card">
          <div className="metric-top"><span>Contact lists</span><List size={19} /></div>
          <div className="metric-value">{lists.length.toLocaleString('en-IN')}</div>
          <div className="metric-detail">Audience segments</div>
        </div>
      </div>

      <section className="panel contacts-panel">
        <div className="panel-heading contacts-toolbar">
          <div>
            <h2>All contacts</h2>
            <p>{visibleContacts.length} contacts displayed</p>
          </div>
          <div className="contact-filters">
            <label className="search-field">
              <Search size={16} />
              <input
                value={search}
                onChange={event => setSearch(event.target.value)}
                placeholder="Search name, phone or email"
              />
            </label>
            <select value={activeList} onChange={event => void loadMembers(event.target.value)}>
              <option value="">All contacts</option>
              {lists.map(list => <option key={list.id} value={list.id}>{list.name}</option>)}
            </select>
          </div>
        </div>

        {activeList && (
          <div className="list-member-toolbar">
            <span>Viewing members of <strong>{lists.find(l => l.id === activeList)?.name}</strong></span>
            <div>
              <button className="secondary-button" onClick={() => setPicker(true)} disabled={loadedList !== activeList || loading}>
                <UserPlus size={14} /> Add contacts
              </button>
            </div>
          </div>
        )}

        {loading ? (
          <div className="panel-empty"><RefreshCw size={20} className="spin" />Loading contacts...</div>
        ) : visibleContacts.length === 0 ? (
          <div className="panel-empty">
            <Users size={25} />
            <strong>No contacts found</strong>
            <span>Add a contact or adjust your search.</span>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Contact</th><th>Phone</th><th>Email</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
              <tbody>
                {visibleContacts.map(contact => (
                  <tr key={contact.id}>
                    <td><strong>{contact.full_name || 'Unnamed contact'}</strong><span className="table-subtitle">{contact.id.slice(0, 8)}</span></td>
                    <td>{contact.phone_number || '—'}</td>
                    <td>{contact.email || '—'}</td>
                    <td><span className={`status-badge ${contact.is_active ? 'status-completed' : 'status-cancelled'}`}><span />{contact.is_active ? 'Active' : 'Inactive'}</span></td>
                    <td>{contact.created_at ? new Date(contact.created_at).toLocaleDateString() : '—'}</td>
                    <td>
                      <div className="row-actions">
                        <button title="Manage consent" aria-label="Manage consent" onClick={() => setConsentContact(contact)}><ShieldCheck size={15} /></button>
                        <button title="Edit contact" onClick={() => openEditContact(contact)}><Edit3 size={15} /></button>
                        {activeList && <button title="Remove from list" onClick={() => void removeFromList(contact)}><UserPlus size={15} /></button>}
                        <button title={contact.is_active ? 'Deactivate' : 'Activate'} onClick={() => void toggleContact(contact)}><CheckCircle2 size={15} /></button>
                        <button title="Delete contact" onClick={() => void deleteContact(contact)}><Trash2 size={15} /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel contact-lists-panel">
        <div className="panel-heading">
          <div><h2>Contact lists</h2><p>Organize your audience for targeted campaigns.</p></div>
          <button className="secondary-button" onClick={() => setShowListForm(true)}><Plus size={15} /> Create list</button>
        </div>
        {lists.length === 0 ? (
          <div className="panel-empty"><List size={23} /><strong>No contact lists yet</strong><span>Create a list to group your contacts.</span></div>
        ) : (
          <div className="contact-list-grid">
            {lists.map(list => (
              <button key={list.id} className={`contact-list-card ${activeList === list.id ? 'selected' : ''}`} onClick={() => void loadMembers(list.id)}>
                <div className="contact-list-card-icon"><List size={18} /></div>
                <strong>{list.name}</strong>
                <span>{list.description || 'No description'}</span>
                <small>Open list members →</small>
              </button>
            ))}
          </div>
        )}
      </section>

      {consentContact && <ConsentDialog contact={consentContact} close={message => {
        setConsentContact(null)
        if (message) setNotice(message)
      }} />}

      {picker && lists.filter(l => l.id === activeList).map(list => (
        <MemberPicker key={list.id} list={list}
          contacts={contacts.filter(c => c.is_active && !memberSet.has(c.id))}
          close={() => setPicker(false)}
          added={count => {
            setPicker(false)
            setSearch('')
            setError('')
            setNotice(count + (count === 1 ? ' contact added to ' : ' contacts added to ') + list.name + '.')
            void loadMembers(list.id)
          }} />
      ))}
      {showImportModal && (
        <ContactImportModal
          lists={lists}
          activeList={activeList}
          onClose={() => setShowImportModal(false)}
          onImported={(message, listId) => {
            setNotice(message)
            setSearch('')
            void refreshData()
            void loadMembers(listId || '')
          }}
        />
      )}

      {(showContactForm || showListForm) && (
        <div className="modal-backdrop" onMouseDown={event => {
          if (event.target === event.currentTarget) {
            setShowContactForm(false)
            setShowListForm(false)
          }
        }}>
          <section className="module-modal">
            <div className="module-modal-heading">
              <div>
                <span className="eyebrow">{showContactForm ? 'CONTACT DETAILS' : 'AUDIENCE SEGMENT'}</span>
                <h2>{showContactForm ? (editing ? 'Edit contact' : 'Add contact') : 'Create contact list'}</h2>
              </div>
              <button className="modal-close" onClick={() => { setShowContactForm(false); setShowListForm(false) }}><X size={19} /></button>
            </div>

            {showContactForm && (
              <form className="module-form" onSubmit={event => void saveContact(event)}>
                <label>Full name<input maxLength={150} value={contactForm.full_name} onChange={event => setContactForm({...contactForm, full_name: event.target.value})} placeholder="Contact name" /></label>
                <label>Phone number<input maxLength={20} value={contactForm.phone_number} onChange={event => setContactForm({...contactForm, phone_number: event.target.value})} placeholder="+919876543210" /></label>
                <label>Email address<input type="email" value={contactForm.email} onChange={event => setContactForm({...contactForm, email: event.target.value})} placeholder="name@example.com" /></label>
                {editing ? <p className="form-hint">Changing a phone number revokes existing consent.</p> :
                  <WhatsAppOptIn value={optIn} onChange={setOptIn} />}
                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={() => setShowContactForm(false)}>Cancel</button>
                  <button className="primary-button" disabled={saving || (!editing && optIn === 'loading')}>{saving ? 'Saving...' : 'Save contact'}</button>
                </div>
              </form>
            )}

            {showListForm && (
              <form className="module-form" onSubmit={event => void createList(event)}>
                <label>List name<input required maxLength={150} value={listForm.name} onChange={event => setListForm({...listForm, name: event.target.value})} placeholder="e.g. Prospective students" /></label>
                <label>Description<textarea rows={3} value={listForm.description} onChange={event => setListForm({...listForm, description: event.target.value})} placeholder="Describe this audience segment" /></label>
                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={() => setShowListForm(false)}>Cancel</button>
                  <button className="primary-button" disabled={saving}>{saving ? 'Creating...' : 'Create list'}</button>
                </div>
              </form>
            )}
          </section>
        </div>
      )}
    </div>
  )
}


