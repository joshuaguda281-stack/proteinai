import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { ChevronDown, Search, Plus } from 'lucide-react'
import { filterSuggestions, suggestionValue } from '../data/proteinSuggestions'
import { LIMITS } from '../api'

// A searchable, editable input. Suggestions help, but whatever the user types is
// always accepted as-is: the list is not a complete database of proteins.
export default function ProteinCombobox({ label, value, onChange, optional = false, hint, placeholder }) {
  const uid = useId()
  const inputId = `${uid}-input`
  const listId = `${uid}-list`
  const hintId = `${uid}-hint`

  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const listRef = useRef(null)

  const groups = useMemo(() => filterSuggestions(value), [value])

  // Flat list of everything selectable, in display order, for keyboard navigation.
  const options = useMemo(() => {
    const list = []
    const typed = value.trim()
    const exact = groups.some(g => g.items.some(i => suggestionValue(i).toLowerCase() === typed.toLowerCase()))
    if (typed && !exact) list.push({ kind: 'custom', value: typed, id: `${uid}-opt-custom` })
    groups.forEach((group, gi) =>
      group.items.forEach((item, ii) =>
        list.push({ kind: 'item', value: suggestionValue(item), item, id: `${uid}-opt-${gi}-${ii}` })
      )
    )
    return list
  }, [groups, value, uid])

  useEffect(() => {
    setActiveIndex(-1)
  }, [value])

  useEffect(() => {
    if (activeIndex < 0) return
    document.getElementById(options[activeIndex]?.id)?.scrollIntoView({ block: 'nearest' })
  }, [activeIndex, options])

  function choose(option) {
    onChange(option.value)
    setOpen(false)
  }

  function onKeyDown(event) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      if (!open) setOpen(true)
      setActiveIndex(i => (options.length === 0 ? -1 : (i + 1) % options.length))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      if (!open) setOpen(true)
      setActiveIndex(i => (options.length === 0 ? -1 : i <= 0 ? options.length - 1 : i - 1))
    } else if (event.key === 'Enter' && open && activeIndex >= 0) {
      event.preventDefault()
      choose(options[activeIndex])
    } else if (event.key === 'Escape' && open) {
      event.preventDefault()
      setOpen(false)
    }
  }

  const listVisible = open && options.length > 0

  return (
    <div className="field combobox">
      <label htmlFor={inputId}>
        {label} {optional && <span className="optional">(optional)</span>}
      </label>
      <div className="combobox-control">
        <Search size={17} aria-hidden="true" className="combobox-icon" />
        <input
          id={inputId}
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck="false"
          aria-expanded={listVisible}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-describedby={hintId}
          aria-activedescendant={listVisible && activeIndex >= 0 ? options[activeIndex]?.id : undefined}
          value={value}
          maxLength={LIMITS.context}
          placeholder={placeholder}
          onChange={event => {
            onChange(event.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
        />
        <button
          type="button"
          className="combobox-toggle"
          tabIndex={-1}
          aria-label={listVisible ? 'Hide suggestions' : 'Show suggestions'}
          onMouseDown={event => event.preventDefault()}
          onClick={() => {
            setOpen(o => !o)
            document.getElementById(inputId)?.focus()
          }}
        >
          <ChevronDown size={18} aria-hidden="true" />
        </button>

        {listVisible && (
          <ul id={listId} role="listbox" aria-label={`${label} suggestions`} className="combobox-list" ref={listRef}>
            {options[0]?.kind === 'custom' && (
              <li
                role="option"
                id={options[0].id}
                aria-selected={activeIndex === 0}
                className={`combobox-option custom ${activeIndex === 0 ? 'active' : ''}`}
                onMouseDown={event => event.preventDefault()}
                onClick={() => choose(options[0])}
              >
                <Plus size={15} aria-hidden="true" />
                <span>
                  Use “<strong>{options[0].value}</strong>” as entered
                </span>
              </li>
            )}
            {groups.map((group, gi) => (
              <li role="presentation" key={group.category}>
                <div className="combobox-group" aria-hidden="true">
                  {group.category}
                </div>
                <ul role="group" aria-label={group.category}>
                  {group.items.map((item, ii) => {
                    const index = options.findIndex(o => o.id === `${uid}-opt-${gi}-${ii}`)
                    const option = options[index]
                    return (
                      <li
                        key={item.label}
                        role="option"
                        id={option.id}
                        aria-selected={activeIndex === index}
                        className={`combobox-option ${activeIndex === index ? 'active' : ''}`}
                        onMouseDown={event => event.preventDefault()}
                        onClick={() => choose(option)}
                      >
                        <span>{item.label}</span>
                        {item.scientific && <em>{item.scientific}</em>}
                      </li>
                    )
                  })}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="hint" id={hintId}>
        {hint ?? 'Pick a suggestion or type any protein name. The list is only a starting point.'}
      </p>
    </div>
  )
}
