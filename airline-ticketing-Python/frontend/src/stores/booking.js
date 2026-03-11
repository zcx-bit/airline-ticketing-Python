import { reactive } from 'vue'

const SEARCH_STORAGE_KEY = 'client_search_params'
const SELECTED_FLIGHT_KEY = 'client_selected_flight'
const BOOKING_DRAFT_KEY = 'client_booking_draft'

function parseJSON(raw, fallback) {
  try {
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function formatDateLocal(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

// Default to “tomorrow” to reduce accidental empty-date searches.
const defaultDepartureDate = formatDateLocal(new Date(Date.now() + 24 * 60 * 60 * 1000))

const defaultSearchParams = {
  origin: '',
  destination: '',
  departure_date: defaultDepartureDate,
  adult_count: 1,
  child_count: 0,
  infant_count: 0,
  cabin_class: 'ECONOMY',
  checked_baggage_pieces: 0,
  include_seat_selection: false
}

const state = reactive({
  landing: null,
  searchParams: { ...defaultSearchParams, ...parseJSON(sessionStorage.getItem(SEARCH_STORAGE_KEY), {}) },
  searchResults: [],
  selectedFlight: parseJSON(sessionStorage.getItem(SELECTED_FLIGHT_KEY), null),
  bookingDraft: {
    ...defaultSearchParams,
    ...parseJSON(sessionStorage.getItem(BOOKING_DRAFT_KEY), {})
  },
  activeOffer: null,
  activeHold: null,
  latestSearchMeta: null
})

function persist() {
  sessionStorage.setItem(SEARCH_STORAGE_KEY, JSON.stringify(state.searchParams))
  sessionStorage.setItem(SELECTED_FLIGHT_KEY, JSON.stringify(state.selectedFlight))
  sessionStorage.setItem(BOOKING_DRAFT_KEY, JSON.stringify(state.bookingDraft))
}

export function useBookingStore() {
  function setLanding(payload) {
    state.landing = payload
  }

  function setSearch(payload) {
    state.searchParams = { ...state.searchParams, ...payload }
    persist()
  }

  function setSearchResults(items, meta = null) {
    state.searchResults = Array.isArray(items) ? items : []
    state.latestSearchMeta = meta
  }

  function selectFlight(flight) {
    state.selectedFlight = flight
    persist()
  }

  function setBookingDraft(payload) {
    state.bookingDraft = { ...state.bookingDraft, ...payload }
    persist()
  }

  function setActiveOffer(offer) {
    state.activeOffer = offer
  }

  function setActiveHold(hold) {
    state.activeHold = hold
  }

  function clearBookingChain() {
    state.activeOffer = null
    state.activeHold = null
  }

  return {
    state,
    defaultSearchParams,
    setLanding,
    setSearch,
    setSearchResults,
    selectFlight,
    setBookingDraft,
    setActiveOffer,
    setActiveHold,
    clearBookingChain
  }
}
