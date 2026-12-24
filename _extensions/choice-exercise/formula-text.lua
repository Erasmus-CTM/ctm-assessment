-- A formula as plain text, for the name that a screen reader gets for an option (AGPL-3.0-or-later).
--
-- MathJax 3 and KaTeX leave a formula out of that name, and Pandoc's plain text gives up on fractions, roots and
-- matrices. This reads the TeX that options hold: fractions, roots, matrices, indices, common symbols. What it does not
-- know keeps its name without the backslash. The module uses no Pandoc or Quarto function.
local M = {}

local SYMBOLS = {
  alpha = "α", beta = "β", gamma = "γ", delta = "δ", epsilon = "ε", varepsilon = "ε", zeta = "ζ", eta = "η", theta = "θ",
  vartheta = "θ", iota = "ι", kappa = "κ", lambda = "λ", mu = "μ", nu = "ν", xi = "ξ", pi = "π", rho = "ρ", sigma = "σ",
  tau = "τ", phi = "φ", varphi = "φ", chi = "χ", psi = "ψ", omega = "ω", Gamma = "Γ", Delta = "Δ", Theta = "Θ",
  Lambda = "Λ", Xi = "Ξ", Pi = "Π", Sigma = "Σ", Phi = "Φ", Psi = "Ψ", Omega = "Ω",
  cdot = " · ", times = " × ", div = " ÷ ", pm = " ± ", mp = " ∓ ", ast = " * ", circ = "∘", oplus = " ⊕ ", otimes = " ⊗ ",
  le = " ≤ ", leq = " ≤ ", ge = " ≥ ", geq = " ≥ ", ne = " ≠ ", neq = " ≠ ", lt = " < ", gt = " > ", approx = " ≈ ", equiv = " ≡ ", sim = " ~ ",
  to = " → ", rightarrow = " → ", longrightarrow = " → ", mapsto = " ↦ ", leftarrow = " ← ", Rightarrow = " ⇒ ", implies = " ⇒ ",
  Leftrightarrow = " ⇔ ", iff = " ⇔ ", ["in"] = " ∈ ", notin = " ∉ ", subset = " ⊂ ", subseteq = " ⊆ ", supset = " ⊃ ",
  cup = " ∪ ", cap = " ∩ ", setminus = " \\ ", emptyset = "∅", varnothing = "∅", forall = "∀", exists = "∃", neg = "¬",
  land = " ∧ ", wedge = " ∧ ", lor = " ∨ ", vee = " ∨ ", perp = " ⊥ ", parallel = " ∥ ", mid = " | ", infty = "∞",
  partial = "∂", nabla = "∇", int = "∫", iint = "∬", oint = "∮", sum = "∑", prod = "∏", ldots = "…", dots = "…", cdots = "…",
  vdots = "…", ddots = "…", prime = "′", degree = "°", langle = "⟨", rangle = "⟩", lvert = "|", rvert = "|", vert = "|",
  lVert = "‖", rVert = "‖", Vert = "‖", lbrace = "{", rbrace = "}", lfloor = "⌊", rfloor = "⌋", lceil = "⌈", rceil = "⌉",
  ell = "ℓ", hbar = "ℏ", Re = "Re", Im = "Im", top = "T", quad = " ", qquad = " ", colon = ":", backslash = "\\",
}
-- Commands without a word of their own: these only change the look of their argument, and these stand alone.
local FONTS, SILENT = {}, {}
for name in ("mathrm mathbf mathit mathsf mathtt mathcal mathfrak boldsymbol bm text textbf textit textrm operatorname boxed mbox"):gmatch("%a+") do
  FONTS[name] = true
end
for name in ("left right middle big Big bigg Bigg bigl bigr Bigl Bigr displaystyle textstyle limits nolimits"):gmatch("%a+") do SILENT[name] = true end
local ACCENTS = {vec = "vector ", hat = "hat ", bar = "bar ", overline = "bar ", tilde = "tilde ", dot = "dot ", ddot = "double dot "}
local DOUBLE = {R = "ℝ", N = "ℕ", Z = "ℤ", Q = "ℚ", C = "ℂ"}
local UP = {["0"] = "⁰", ["1"] = "¹", ["2"] = "²", ["3"] = "³", ["4"] = "⁴", ["5"] = "⁵", ["6"] = "⁶", ["7"] = "⁷", ["8"] = "⁸",
  ["9"] = "⁹", ["-"] = "⁻", ["+"] = "⁺", n = "ⁿ"}
local DOWN = {["0"] = "₀", ["1"] = "₁", ["2"] = "₂", ["3"] = "₃", ["4"] = "₄", ["5"] = "₅", ["6"] = "₆", ["7"] = "₇", ["8"] = "₈", ["9"] = "₉"}

local function tidy(text) return (text:gsub("%s+", " "):match("^%s*(.-)%s*$")) end
-- One sign or one number stands alone; anything longer gets brackets, so that 1/(2x) and 1/2 x differ.
local function grouped(text)
  text = tidy(text)
  if text:match("^%d[%d%.,]*$") or (utf8.len(text) or 2) <= 1 or text:match("^%b()$") then return text end
  return "(" .. text .. ")"
end
local function script(text, set, sign)
  text = tidy(text)
  if text == "′" or text == "∘" then return text == "∘" and "°" or text end
  local out = {}
  for char in text:gmatch(".") do
    if not set[char] then return sign .. grouped(text), true end
    out[#out + 1] = set[char]
  end
  return table.concat(out)
end

local read, unit

-- One argument: a group in braces, a command with its own arguments, or a single character. Empty at the end.
local function argument(tex, at)
  at = tex:match("^%s*()", at) or #tex + 1
  if at > #tex then return "", #tex + 1 end
  return unit(tex, at)
end

-- Where the \end{kind} of a \begin{kind} stands; `from` is behind that \begin.
local function closing(tex, kind, from)
  local depth = 1
  while true do
    local first, last, word, name = tex:find("\\(%a+){(%a+%*?)}", from)
    if not first then return nil end
    if name == kind and word == "begin" then depth = depth + 1 elseif name == kind and word == "end" then depth = depth - 1 end
    if depth == 0 then return first, last end
    from = first + 1
  end
end

local function rows(body)
  local lines, inner = {}, {}
  -- The rows of a matrix inside are its own.
  local at = 1
  while true do
    local first, last, kind = body:find("\\begin{(%a+%*?)}", at)
    local stop = first and select(2, closing(body, kind, last + 1))
    if not stop then break end
    inner[#inner + 1] = read(body:sub(first, stop))
    body = body:sub(1, first - 1) .. "\1" .. body:sub(stop + 1)
    at = first + 1
  end
  for line in (body:gsub("\\\\%s*%[[%d%.%-]+%a+%]", "\\\\") .. "\\\\"):gmatch("(.-)\\\\") do
    local cells = {}
    for cell in (line .. "&"):gmatch("([^&]*)&") do cells[#cells + 1] = tidy(read(cell)) end
    -- A comma can be part of a number.
    local text = table.concat(cells, line:find(",", 1, true) and " | " or ", ")
    if text:match("[^,|%s]") then lines[#lines + 1] = text end
  end
  local count = 0
  return (table.concat(lines, "; "):gsub("\1", function() count = count + 1 return inner[count] end))
end

-- \begin{kind} ... \end{kind}; `after` stands behind \begin.
local function environment(tex, after)
  local kind, start = tex:match("^{(%a+%*?)}()", after)
  local first, last
  if kind then first, last = closing(tex, kind, start) end
  if not first then return "", #tex + 1 end
  kind = kind:gsub("%*", "")
  local body = tex:sub(start, first - 1)
  if kind == "array" then body = body:gsub("^%s*%b{}", "") end
  if not kind:match("matrix$") then return rows(body), last + 1 end
  local bars = kind == "vmatrix" and "|" or kind == "Vmatrix" and "‖"
  return (bars or "(") .. rows(body) .. (bars or ")"), last + 1
end

-- What stands at `at`, as text, and the place behind it.
unit = function(tex, at)
  local char = tex:match("^" .. utf8.charpattern, at)
  if not char or char == "" then char = tex:sub(at, at) end
  if char == "{" then
    local group, after = tex:match("^(%b{})()", at)
    if group then
      local text = read(group:sub(2, -2))
      -- (x²)³ is not x²³.
      if group:find("[%^_]") and tex:match("^%s*[%^_]", after) then text = "(" .. tidy(text) .. ")" end
      return text, after
    end
    return "", at + 1
  elseif char == "^" or char == "_" then
    local inside, after = argument(tex, at + 1)
    local text, signed = script(inside, char == "^" and UP or DOWN, char)
    return text .. (signed and tex:match("^[%w\\]", after) and " " or ""), after
  elseif char == "'" then return "′", at + 1
  elseif char == "~" or char == "&" or char == "}" then return " ", at + 1
  elseif char ~= "\\" then return char, at + #char end

  local name, after = tex:match("^\\(%a+)%*?()", at)
  if not name then
    local sign = tex:match("^" .. utf8.charpattern, at + 1) or ""
    return (sign:match("^[,;:!%s\\]$") and " " or sign == "|" and "‖" or sign), at + 1 + math.max(#sign, 1)
  elseif name == "begin" then return environment(tex, after)
  elseif name:match("^[dtc]?frac$") or name:match("^[dt]?binom$") then
    local over, under
    over, after = argument(tex, after)
    under, after = argument(tex, after)
    if name:match("binom$") then return "(" .. tidy(over) .. " choose " .. tidy(under) .. ")", after end
    return " " .. grouped(over) .. "/" .. grouped(under) .. " ", after
  elseif name == "sqrt" then
    local degree, past = tex:match("^%s*(%b[])()", after)
    local inside
    inside, after = argument(tex, past or after)
    if degree then return " root " .. tidy(read(degree:sub(2, -2))) .. " of (" .. tidy(inside) .. ")", after end
    return "√(" .. tidy(inside) .. ")", after
  elseif name == "mathbb" then
    local inside
    inside, after = argument(tex, after)
    return DOUBLE[tidy(inside)] or inside, after
  elseif ACCENTS[name] then
    local inside
    inside, after = argument(tex, after)
    return ACCENTS[name] .. grouped(inside), after
  elseif FONTS[name] then
    local inside
    inside, after = argument(tex, after)
    -- A word, such as rank, does not run into the letter behind it.
    return inside .. ((utf8.len(inside) or 0) > 1 and tex:match("^[%a\\]", after) and " " or ""), after
  elseif SILENT[name] then
    -- \left. and \right. stand for no bracket.
    return "", (name == "left" or name == "right") and tex:match("^%s*%.()", after) or after
  end
  if name:match("phantom$") then return "", select(2, argument(tex, after)) end  -- takes space only
  if not SYMBOLS[name] and tex:match("^%s*\\[dtc]?frac", after) then
    -- A function of a fraction, not a fraction with the function above its line.
    local inside
    inside, after = argument(tex, after)
    return " " .. name .. " (" .. tidy(inside) .. ") ", after
  end
  return SYMBOLS[name] or (" " .. name .. " "), after
end

read = function(tex)
  local out, at = {}, 1
  while at <= #tex do out[#out + 1], at = unit(tex, at) end
  return table.concat(out)
end

function M.text(tex)
  return (tidy(read(tex)):gsub("([%(%[]) ", "%1"):gsub("(∫) ", "%1"):gsub(" ([%),;%]_])", "%1"))
end

return M
