<script setup lang="ts">
/**
 * BengaliPage.vue — /bengali ("Bangla" in the nav).
 *
 * The Anna's Archive Bengali universe (catalogue file on the server,
 * see docs/wiki/Bengali.md) joined live against the books DB:
 * coverage cards, tier / AA-source / acquisition-source / status
 * breakdowns, recent additions, and a filterable, paginated table
 * with per-book have/missing status.
 */
import { computed, onMounted, ref, watch } from "vue"
import { RouterLink } from "vue-router"
import {
  BookCheck,
  BookCopy,
  BookX,
  Database,
  Languages,
  RefreshCw,
  Search,
} from "lucide-vue-next"
import Button from "@/components/ui/Button.vue"
import Input from "@/components/ui/Input.vue"
import Card from "@/components/ui/Card.vue"
import Badge from "@/components/ui/Badge.vue"
import { api } from "@/composables/useApi"
import { useToast } from "@/composables/useToast"

interface BreakdownRow {
  key: string
  total: number
  have: number
  missing: number
  coverage_pct: number
}
interface CountRow {
  key: string
  count: number
}
interface RecentAddition {
  book_id: number | null
  title: string
  author: string | null
  tier: string | null
  aa_source: string | null
  acquisition_source: string | null
  status: string | null
  match_type: string
  acquired_at: string | null
}
interface Summary {
  available: boolean
  catalogue: { path: string; records: number; modified_at: string } | null
  expected_paths?: string[]
  hint?: string
  total: number
  have: number
  missing: number
  tracked: number
  coverage_pct: number
  local_file_count: number
  db_matched_records: number
  db_matched_books: number
  by_tier: BreakdownRow[]
  by_aa_source: BreakdownRow[]
  by_aa_source_all: BreakdownRow[]
  by_acquisition_source: CountRow[]
  by_status: CountRow[]
  by_extension: BreakdownRow[]
  recent_additions: RecentAddition[]
  filters: {
    tiers: string[]
    aa_sources: string[]
    acquisition_sources: string[]
    statuses: string[]
    extensions: string[]
  }
}
interface BengaliBook {
  md5: string
  title: string
  author: string | null
  publisher: string | null
  year: number | null
  aa_source: string | null
  aa_sources: string[]
  extension: string | null
  filesize: number | null
  tier: string | null
  has_local_file: boolean
  have: boolean
  tracked: boolean
  match_type: string
  acquisition_source: string | null
  db: {
    id: number
    source: string
    status: string
    format: string | null
    has_file: boolean
    acquired_at: string | null
  } | null
}
interface BooksPage {
  available: boolean
  books: BengaliBook[]
  total: number
  limit: number
  offset: number
}

const toast = useToast()
const summary = ref<Summary | null>(null)
const books = ref<BengaliBook[]>([])
const booksTotal = ref(0)
const loadingSummary = ref(true)
const loadingBooks = ref(false)
const error = ref<string | null>(null)

const q = ref("")
const haveFilter = ref<"" | "have" | "missing" | "tracked">("")
const tier = ref("")
const aaSource = ref("")
const acquisitionSource = ref("")
const status = ref("")
const sort = ref("have_first")
const page = ref(1)
const pageSize = 50

const pageCount = computed(() => Math.max(1, Math.ceil(booksTotal.value / pageSize)))
const rangeStart = computed(() =>
  booksTotal.value === 0 ? 0 : (page.value - 1) * pageSize + 1,
)
const rangeEnd = computed(() =>
  Math.min(booksTotal.value, page.value * pageSize),
)

const TIER_LABELS: Record<string, string> = {
  known: "Known Bengali (AA language=bn)",
  script: "Bengali script in title",
  author: "Known Bengali author",
  translit: "Transliterated title",
  unknown: "Unknown",
}
const tierLabel = (key: string) => TIER_LABELS[key] ?? key

function fmt(n: number): string {
  return n.toLocaleString("en-IN")
}
function fmtSize(bytes: number | null): string {
  if (!bytes) return "—"
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}
function fmtDate(iso: string | null): string {
  if (!iso) return "—"
  const d = new Date(iso.replace(" ", "T") + (iso.endsWith("Z") ? "" : "Z"))
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })
}
function statusVariant(book: BengaliBook): "success" | "warning" | "danger" | "muted" | "info" {
  if (book.have) return "success"
  if (!book.tracked) return "muted"
  if (book.db?.status === "failed") return "danger"
  return "warning"
}
function statusLabel(book: BengaliBook): string {
  if (book.have) return book.db ? `have · ${book.db.status}` : "have · local"
  if (book.tracked) return book.db?.status ?? "tracked"
  return "missing"
}

async function loadSummary() {
  loadingSummary.value = true
  try {
    summary.value = await api<Summary>("/api/bengali/summary")
    error.value = null
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loadingSummary.value = false
  }
}

async function loadBooks() {
  if (summary.value && !summary.value.available) return
  loadingBooks.value = true
  const params = new URLSearchParams({
    limit: String(pageSize),
    offset: String((page.value - 1) * pageSize),
    sort: sort.value,
  })
  if (q.value.trim()) params.set("q", q.value.trim())
  if (haveFilter.value) params.set("have", haveFilter.value)
  if (tier.value) params.set("tier", tier.value)
  if (aaSource.value) params.set("source", aaSource.value)
  if (acquisitionSource.value) params.set("acquisition_source", acquisitionSource.value)
  if (status.value) params.set("status", status.value)
  try {
    const out = await api<BooksPage>(`/api/bengali/books?${params}`)
    books.value = out.books
    booksTotal.value = out.total
  } catch (e: any) {
    toast.error("Could not load Bangla books", String(e?.message ?? e))
  } finally {
    loadingBooks.value = false
  }
}

async function refresh() {
  await loadSummary()
  await loadBooks()
}

let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(q, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    page.value = 1
    void loadBooks()
  }, 350)
})
watch([haveFilter, tier, aaSource, acquisitionSource, status, sort], () => {
  page.value = 1
  void loadBooks()
})
watch(page, () => void loadBooks())

onMounted(refresh)
</script>

<template>
  <div class="p-4 md:p-6 space-y-4">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="text-2xl font-semibold tracking-tight flex items-center gap-2">
        <Languages class="w-6 h-6 text-primary" /> Bangla
      </h1>
      <Badge v-if="summary?.available" variant="muted">
        {{ fmt(summary.total) }} in the AA Bengali universe
      </Badge>
      <div class="flex-1"></div>
      <Button variant="subtle" size="sm" :loading="loadingSummary" @click="refresh">
        <RefreshCw class="w-4 h-4" /> Refresh
      </Button>
    </div>

    <Card v-if="error" class="p-6 text-center">
      <p class="text-destructive text-sm">Could not load the Bangla dashboard: {{ error }}</p>
      <Button class="mt-3" size="sm" variant="outline" @click="refresh">Try again</Button>
    </Card>

    <!-- No catalogue file installed on the server yet -->
    <Card v-else-if="summary && !summary.available" class="p-8 text-center space-y-3">
      <Database class="w-8 h-8 mx-auto opacity-50" />
      <p class="font-medium">No Bengali catalogue installed yet</p>
      <p class="text-sm text-muted-foreground max-w-xl mx-auto">
        Build it from the raw list with
        <code class="text-xs">scripts/build_bengali_catalog.py</code>
        and place the result at one of these paths on the server
        (or set <code class="text-xs">BENGALI_CATALOG_PATH</code>):
      </p>
      <ul class="text-xs font-mono text-muted-foreground space-y-1">
        <li v-for="p in summary.expected_paths" :key="p">{{ p }}</li>
      </ul>
    </Card>

    <template v-else-if="summary">
      <!-- Coverage cards -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="bg-card border border-border rounded-xl p-4 shadow-sm">
          <div class="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <BookCopy class="w-3.5 h-3.5" /><span>Bengali universe</span>
          </div>
          <div class="text-2xl font-bold tabular-nums">{{ fmt(summary.total) }}</div>
          <div class="text-[10px] text-muted-foreground mt-1">
            catalogue records · updated {{ fmtDate(summary.catalogue?.modified_at ?? null) }}
          </div>
        </div>
        <div class="bg-card border border-border rounded-xl p-4 shadow-sm">
          <div class="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <BookCheck class="w-3.5 h-3.5" /><span>Have</span>
          </div>
          <div class="text-2xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
            {{ fmt(summary.have) }}
            <span class="text-sm font-medium">({{ summary.coverage_pct.toFixed(2) }}%)</span>
          </div>
          <div class="h-1.5 mt-2 rounded-full bg-muted overflow-hidden">
            <div
              class="h-full bg-emerald-500 rounded-full"
              :style="{ width: `${Math.min(100, summary.coverage_pct)}%` }"
            ></div>
          </div>
        </div>
        <div class="bg-card border border-border rounded-xl p-4 shadow-sm">
          <div class="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <BookX class="w-3.5 h-3.5" /><span>Missing</span>
          </div>
          <div class="text-2xl font-bold tabular-nums">{{ fmt(summary.missing) }}</div>
          <div class="text-[10px] text-muted-foreground mt-1">
            not held locally or in the library
          </div>
        </div>
        <div class="bg-card border border-border rounded-xl p-4 shadow-sm">
          <div class="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <Database class="w-3.5 h-3.5" /><span>Tracked / local</span>
          </div>
          <div class="text-2xl font-bold tabular-nums">
            {{ fmt(summary.db_matched_books) }}
            <span class="text-sm font-medium text-muted-foreground">
              DB books · {{ fmt(summary.local_file_count) }} local files
            </span>
          </div>
          <div class="text-[10px] text-muted-foreground mt-1">
            {{ fmt(summary.db_matched_records) }} catalogue records match a DB row
            (editions of one title count separately)
          </div>
        </div>
      </div>

      <!-- Breakdowns -->
      <div class="grid md:grid-cols-2 xl:grid-cols-4 gap-3">
        <Card class="p-4 space-y-2">
          <h2 class="text-sm font-semibold">By tier</h2>
          <div v-for="row in summary.by_tier" :key="row.key" class="text-xs">
            <div class="flex justify-between gap-2">
              <span :title="tierLabel(row.key)">{{ row.key }}</span>
              <span class="tabular-nums text-muted-foreground">
                {{ fmt(row.have) }} / {{ fmt(row.total) }} · {{ row.coverage_pct.toFixed(1) }}%
              </span>
            </div>
            <div class="h-1 mt-1 rounded-full bg-muted overflow-hidden">
              <div class="h-full bg-primary rounded-full" :style="{ width: `${row.coverage_pct}%` }"></div>
            </div>
          </div>
        </Card>

        <Card class="p-4 space-y-2">
          <h2 class="text-sm font-semibold">By AA source</h2>
          <div v-for="row in summary.by_aa_source" :key="row.key" class="text-xs">
            <div class="flex justify-between gap-2">
              <span class="font-mono">{{ row.key }}</span>
              <span class="tabular-nums text-muted-foreground">
                {{ fmt(row.have) }} / {{ fmt(row.total) }} · {{ row.coverage_pct.toFixed(1) }}%
              </span>
            </div>
            <div class="h-1 mt-1 rounded-full bg-muted overflow-hidden">
              <div class="h-full bg-primary rounded-full" :style="{ width: `${row.coverage_pct}%` }"></div>
            </div>
          </div>
          <p class="text-[10px] text-muted-foreground pt-1">
            Primary source per record. Counting every source a record sits in:
            <span v-for="(row, i) in summary.by_aa_source_all" :key="row.key">
              {{ row.key }} {{ fmt(row.total) }}<span v-if="i < summary.by_aa_source_all.length - 1"> · </span>
            </span>
          </p>
        </Card>

        <Card class="p-4 space-y-2">
          <h2 class="text-sm font-semibold">Have, by acquisition source</h2>
          <div
            v-for="row in summary.by_acquisition_source"
            :key="row.key"
            class="flex justify-between text-xs"
          >
            <span>{{ row.key === "local_only" ? "local collection (not in DB)" : row.key }}</span>
            <span class="tabular-nums font-medium">{{ fmt(row.count) }}</span>
          </div>
          <h2 class="text-sm font-semibold pt-2">By format</h2>
          <div
            v-for="row in summary.by_extension.slice(0, 5)"
            :key="row.key"
            class="flex justify-between text-xs"
          >
            <span class="font-mono uppercase">{{ row.key }}</span>
            <span class="tabular-nums text-muted-foreground">
              {{ fmt(row.have) }} / {{ fmt(row.total) }}
            </span>
          </div>
        </Card>

        <Card class="p-4 space-y-2">
          <h2 class="text-sm font-semibold">By status</h2>
          <div
            v-for="row in summary.by_status"
            :key="row.key"
            class="flex justify-between text-xs"
          >
            <span>{{ row.key === "local_only" ? "local only" : row.key }}</span>
            <span class="tabular-nums font-medium">{{ fmt(row.count) }}</span>
          </div>
          <p class="text-[10px] text-muted-foreground pt-1">
            Tracked catalogue records by their DB status, plus local-only copies.
            Everything else is missing.
          </p>
        </Card>
      </div>

      <!-- Recent additions -->
      <Card v-if="summary.recent_additions.length" class="p-4">
        <h2 class="text-sm font-semibold mb-2">Recent additions</h2>
        <ul class="divide-y divide-border/60">
          <li
            v-for="item in summary.recent_additions"
            :key="`${item.book_id}-${item.title}`"
            class="py-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm"
          >
            <RouterLink
              v-if="item.book_id"
              :to="`/book/${item.book_id}`"
              class="font-medium hover:underline"
            >
              {{ item.title }}
            </RouterLink>
            <span v-else class="font-medium">{{ item.title }}</span>
            <span v-if="item.author" class="text-muted-foreground text-xs">{{ item.author }}</span>
            <span class="flex-1"></span>
            <Badge variant="info">{{ item.acquisition_source }}</Badge>
            <Badge variant="muted">{{ item.tier }}</Badge>
            <span class="text-xs text-muted-foreground tabular-nums">
              {{ fmtDate(item.acquired_at) }}
            </span>
          </li>
        </ul>
      </Card>

      <!-- Filters -->
      <Card class="p-3 space-y-3">
        <div class="flex flex-wrap gap-2 items-center">
          <div class="relative flex-1 min-w-52">
            <Search class="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input v-model="q" placeholder="Search title, author, publisher or md5…" class="pl-8" />
          </div>
          <div class="inline-flex rounded-md border border-border overflow-hidden text-xs">
            <button
              v-for="opt in [
                { v: '', label: 'All' },
                { v: 'have', label: 'Have' },
                { v: 'missing', label: 'Missing' },
                { v: 'tracked', label: 'Tracked' },
              ]"
              :key="opt.v"
              type="button"
              :class="[
                'px-3 py-2 transition-colors',
                haveFilter === opt.v
                  ? 'bg-primary text-primary-foreground'
                  : 'hover:bg-accent/40 text-muted-foreground',
              ]"
              @click="haveFilter = opt.v as typeof haveFilter"
            >
              {{ opt.label }}
            </button>
          </div>
        </div>
        <div class="flex flex-wrap gap-2">
          <select v-model="tier" class="h-9 px-2 rounded-md border border-input bg-background text-sm" aria-label="Tier">
            <option value="">All tiers</option>
            <option v-for="t in summary.filters.tiers" :key="t" :value="t">{{ tierLabel(t) }}</option>
          </select>
          <select v-model="aaSource" class="h-9 px-2 rounded-md border border-input bg-background text-sm" aria-label="AA source">
            <option value="">All AA sources</option>
            <option v-for="s in summary.filters.aa_sources" :key="s" :value="s">{{ s }}</option>
          </select>
          <select v-model="acquisitionSource" class="h-9 px-2 rounded-md border border-input bg-background text-sm" aria-label="Acquisition source">
            <option value="">All acquisition sources</option>
            <option v-for="s in summary.filters.acquisition_sources" :key="s" :value="s">
              {{ s === "local_only" ? "local only" : s }}
            </option>
          </select>
          <select v-model="status" class="h-9 px-2 rounded-md border border-input bg-background text-sm" aria-label="Status">
            <option value="">All statuses</option>
            <option v-for="s in summary.filters.statuses" :key="s" :value="s">{{ s }}</option>
            <option value="missing">missing</option>
          </select>
          <select v-model="sort" class="h-9 px-2 rounded-md border border-input bg-background text-sm" aria-label="Sort">
            <option value="have_first">Have first</option>
            <option value="title">Title</option>
            <option value="author">Author</option>
            <option value="year_desc">Year (newest)</option>
            <option value="year_asc">Year (oldest)</option>
            <option value="size_desc">Size (largest)</option>
          </select>
        </div>
      </Card>

      <!-- Books table (desktop) -->
      <Card class="overflow-hidden hidden md:block">
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-xs text-muted-foreground border-b border-border">
              <tr class="text-left">
                <th class="px-4 py-3">Title</th>
                <th class="px-4 py-3">Tier</th>
                <th class="px-4 py-3">AA source</th>
                <th class="px-4 py-3">Format</th>
                <th class="px-4 py-3">Ours via</th>
                <th class="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="book in books" :key="book.md5" class="border-b border-border/60 last:border-0">
                <td class="px-4 py-3">
                  <RouterLink v-if="book.db" :to="`/book/${book.db.id}`" class="font-medium hover:underline">
                    {{ book.title || "(untitled)" }}
                  </RouterLink>
                  <span v-else class="font-medium">{{ book.title || "(untitled)" }}</span>
                  <div class="text-xs text-muted-foreground">
                    {{ book.author ?? "unknown author" }}
                    <span v-if="book.year"> · {{ book.year }}</span>
                    <span v-if="book.publisher"> · {{ book.publisher }}</span>
                  </div>
                </td>
                <td class="px-4 py-3"><Badge variant="muted">{{ book.tier ?? "—" }}</Badge></td>
                <td class="px-4 py-3 text-xs font-mono">
                  {{ book.aa_source ?? "—" }}
                  <span v-if="book.aa_sources.length > 1" class="text-muted-foreground">
                    (+{{ book.aa_sources.length - 1 }})
                  </span>
                </td>
                <td class="px-4 py-3 text-xs">
                  <span class="font-mono uppercase">{{ book.extension ?? "—" }}</span>
                  <span class="text-muted-foreground"> · {{ fmtSize(book.filesize) }}</span>
                </td>
                <td class="px-4 py-3 text-xs">
                  {{ book.acquisition_source === "local_only" ? "local collection" : book.acquisition_source ?? "—" }}
                  <span v-if="book.match_type !== 'none'" class="text-muted-foreground">
                    ({{ book.match_type }})
                  </span>
                </td>
                <td class="px-4 py-3">
                  <Badge :variant="statusVariant(book)">{{ statusLabel(book) }}</Badge>
                </td>
              </tr>
              <tr v-if="!books.length">
                <td colspan="6" class="px-4 py-10 text-center text-muted-foreground text-sm">
                  {{ loadingBooks ? "Loading…" : "No books match these filters." }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      <!-- Books list (mobile) -->
      <div class="md:hidden space-y-2">
        <article
          v-for="book in books"
          :key="book.md5"
          class="bg-card border border-border rounded-lg p-3 space-y-1.5"
        >
          <div class="flex items-start gap-2">
            <div class="flex-1 min-w-0">
              <RouterLink v-if="book.db" :to="`/book/${book.db.id}`" class="font-medium hover:underline">
                {{ book.title || "(untitled)" }}
              </RouterLink>
              <span v-else class="font-medium">{{ book.title || "(untitled)" }}</span>
              <p class="text-xs text-muted-foreground">
                {{ book.author ?? "unknown author" }}
                <span v-if="book.year"> · {{ book.year }}</span>
              </p>
            </div>
            <Badge :variant="statusVariant(book)">{{ statusLabel(book) }}</Badge>
          </div>
          <p class="text-[11px] text-muted-foreground">
            {{ book.tier }} · AA {{ book.aa_source }} ·
            <span class="uppercase">{{ book.extension }}</span> {{ fmtSize(book.filesize) }}
            <span v-if="book.acquisition_source">
              · via {{ book.acquisition_source === "local_only" ? "local" : book.acquisition_source }}
            </span>
          </p>
        </article>
        <p v-if="!books.length" class="text-center text-muted-foreground text-sm py-8">
          {{ loadingBooks ? "Loading…" : "No books match these filters." }}
        </p>
      </div>

      <!-- Pagination -->
      <div class="flex items-center gap-3 text-sm">
        <span class="text-muted-foreground tabular-nums">
          {{ fmt(rangeStart) }}–{{ fmt(rangeEnd) }} of {{ fmt(booksTotal) }}
        </span>
        <div class="flex-1"></div>
        <Button size="sm" variant="outline" :disabled="page <= 1 || loadingBooks" @click="page--">
          Previous
        </Button>
        <span class="tabular-nums text-muted-foreground">Page {{ page }} / {{ fmt(pageCount) }}</span>
        <Button
          size="sm"
          variant="outline"
          :disabled="page >= pageCount || loadingBooks"
          @click="page++"
        >
          Next
        </Button>
      </div>
    </template>

    <p v-else class="text-center text-muted-foreground text-sm py-12">Loading Bangla dashboard…</p>
  </div>
</template>
