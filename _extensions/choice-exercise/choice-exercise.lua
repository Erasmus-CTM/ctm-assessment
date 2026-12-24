-- choice-exercise: questions with options, checked in the browser (AGPL-3.0-or-later).
--
-- A part of CTM Assessment. Its library ctm-libs (settings, languages, saved answers, AI feedback) is found by the
-- canonical bootstrap, which stops the render with the install command when CTM Assessment is missing, and with the
-- update command when its ctm-libs is older than interface level 6 (the settings section, texts and feedback policy of
-- choice-exercise).
--
-- A block is read by question.lua. Question, options, hints, notes and explanation are then ordinary Quarto Markdown:
-- formulas, code, images, cross-references and shortcodes work in all of them. In HTML
--   * the question and the options stand on the page, also without JavaScript;
--   * the notes and the explanation wait in <template> elements, which neither the page nor the site search shows;
--   * which options are right stands in the exercise's JSON. A student who opens the page source can read it.
-- Other formats print the question with empty boxes.
local ctm = dofile(quarto.utils.resolve_path("ctm-bootstrap.lua"))("choice-exercise", {api = 6})
local questions = dofile(quarto.utils.resolve_path("question.lua"))

local NAME = "choice-exercise"
-- Part of the hash that ties a saved answer to its question. Raise it when the same choice is graded differently.
local SCORING = 1
-- How the AI reads formulas: \(x\) and \[x\]. Extensions that need attributes or raw HTML are off.
local AI_MARKDOWN = "markdown-tex_math_dollars+tex_math_single_backslash-raw_html-raw_attribute-raw_tex-fenced_divs-bracketed_spans"
  .. "-native_divs-native_spans-header_attributes-fenced_code_attributes-link_attributes-smart-citations"

local lang = "en"
local feedbackWanted, feedbackOn, needFeedback = false, false, false
local defaults = {shuffle = "true", partial = false, reason = "auto"}
local counter, ready = 0, false
local problems = {}

local function html() return quarto.doc.is_format("html:js") end
local function isExercise(b) return b.classes:includes(NAME) or b.classes:includes("{" .. NAME .. "}") end

local function escape(value)
  return (tostring(value):gsub("&", "&amp;"):gsub('"', "&quot;"):gsub("<", "&lt;"):gsub(">", "&gt;"))
end
local function raw(text) return pandoc.RawBlock("html", text) end
-- JSON for a <script>: text such as "</script>" cannot end it.
local function scriptJson(value)
  return (quarto.json.encode(value):gsub("<", "\\u003c"):gsub(">", "\\u003e"):gsub("&", "\\u0026"))
end
local function text(key, ...) return ctm.locale.text(NAME, key, lang, ...) end

local function extensionVersion()
  local file = io.open(quarto.utils.resolve_path("_extension.yml"), "r")
  local version = file and file:read("*a"):match("\nversion:%s*['\"]?([%w%.%-]+)")
  if file then file:close() end
  return version or "0"
end

-- The `#| key: value` lines at the top of the block; the rest is the question.
local function parseOptions(source)
  local opts, body, top = {}, {}, true
  for line in (source:gsub("\r\n?", "\n") .. "\n"):gmatch("([^\n]*)\n") do
    local key, value = line:match("^%s*#|%s*(.-):%s*(.-)%s*$")
    if top and key then opts[key] = value:match('^"(.*)"$') or value:match("^'(.*)'$") or value
    else
      if line:match("%S") then top = false end
      body[#body + 1] = line
    end
  end
  return opts, table.concat(body, "\n")
end

-- A misspelt option would change nothing without a word. `ctm-assessment: strict: true` turns the warning into a stop.
local function warnUnknownOptions(opts, name)
  local file = io.open(quarto.utils.resolve_path("options.yml"), "r")
  if not file then return end
  local listed = file:read("*a")
  file:close()
  for _, option in ipairs(dofile(quarto.utils.resolve_path("option-names.lua")).unknown(opts, listed)) do
    quarto.log.warning(NAME .. ": " .. name .. ": `#| " .. option.name .. "` is not an option of choice-exercise"
      .. (option.suggestion and (" (did you mean `" .. option.suggestion .. "`?)") or "") .. " and is ignored.")
  end
end

-- An option of the block with a fixed set of values, else the page's setting.
local function oneOf(value, key, values, default, problem)
  if value == nil or value == "" then return default end
  for _, allowed in ipairs(values) do if value == allowed then return value end end
  problem("has `#| " .. key .. ": " .. value .. "`. Use " .. table.concat(values, ", ", 1, #values - 1) .. " or " .. values[#values] .. ".")
  return default
end

-- Markdown to blocks through Quarto. A heading becomes a bold line, so that it does not enter the table of contents.
local function blocksOf(markdown)
  local blocks = pandoc.Blocks(quarto.utils.string_to_blocks(markdown))
  return blocks:walk({Header = function(h)
    if not html() then return pandoc.Para({pandoc.Strong(h.content)}) end
    return pandoc.Div({pandoc.Para(h.content)}, pandoc.Attr("", {"choice-exercise-title"}))
  end})
end
-- A single paragraph without its <p>, for the text beside a box.
local function compact(blocks)
  if #blocks == 1 and blocks[1].t == "Para" then return pandoc.Blocks({pandoc.Plain(blocks[1].content)}) end
  return blocks
end
local function forAI(blocks)
  return (pandoc.write(pandoc.Pandoc(blocks), AI_MARKDOWN, {wrap_text = "none"}):gsub("%s+$", ""))
end
local function plain(blocks)
  return (pandoc.write(pandoc.Pandoc(blocks), "plain", {wrap_text = "none"}):gsub("%s+", " "):match("^%s*(.-)%s*$"))
end

-- The words, formulas and code of some blocks, without their layout: two options are the same when this is. Saved
-- answers depend on it, so it must not change with Pandoc's writers.
local function fingerprint(blocks)
  local out = {}
  local function put(value) out[#out + 1] = value end
  blocks:walk({
    traverse = "topdown",
    Str = function(e) put(e.text) end, Space = function() put(" ") end, SoftBreak = function() put(" ") end,
    LineBreak = function() put(" ") end, Math = function(e) put("$" .. e.text .. "$") end,
    Code = function(e) put("`" .. e.text .. "`") end, CodeBlock = function(e) put("`" .. e.text .. "`") end,
    Image = function(e) put("![" .. e.src .. "]") end, RawInline = function(e) put(e.text) end,
    Quoted = function(e) put(e.quotetype == "SingleQuote" and "'" or '"') end, Strikeout = function() put("~~") end,
    Superscript = function() put("^") end, Subscript = function() put("~") end,
    RawBlock = function(e) put(e.text) end, Para = function() put(" ") end, Plain = function() put(" ") end,
  })
  return (table.concat(out):gsub("%s+", " "):match("^%s*(.-)%s*$"))
end
local function hash(value, length) return pandoc.utils.sha1(value):sub(1, length) end
local function hasMath(blocks)
  local found = false
  blocks:walk({Math = function() found = true end})
  return found
end

local function setup()
  if ready then return end
  ready = true
  ctm.layout.use()
  ctm.locale.use(NAME)
  quarto.doc.add_html_dependency({
    name = NAME, version = extensionVersion(), stylesheets = {"choice-exercise.css"},
    scripts = {{path = "choice-exercise.js", afterBody = true}},
  })
end

-- PDF, Word, Markdown and other formats: the question with empty boxes, and nothing that tells the answer.
local function printed(question, stem, options)
  local list = {}
  for _, option in ipairs(options) do
    local blocks = pandoc.Blocks(option.blocks)
    local first = blocks[1]
    local marks = {pandoc.Str("☐"), pandoc.Space()}
    if first and (first.t == "Plain" or first.t == "Para") then
      local content = pandoc.Inlines(marks)
      content:extend(first.content)
      blocks[1] = first.t == "Plain" and pandoc.Plain(content) or pandoc.Para(content)
    else blocks:insert(1, pandoc.Plain(marks)) end
    list[#list + 1] = blocks
  end
  local out = pandoc.Blocks(stem)
  out:insert(pandoc.Para({pandoc.Emph(text(question.multiple and "chooseMany" or "chooseOne"))}))
  out:insert(pandoc.BulletList(list))
  return out
end

local function render(el)
  if not isExercise(el) then return nil end
  counter = counter + 1
  local id = NAME .. "-" .. counter
  local opts, body = parseOptions(el.text)
  local name = opts["label"] or id
  local function problem(message) problems[#problems + 1] = name .. " " .. message end
  warnUnknownOptions(opts, name)

  local question = questions.read(body)
  for _, message in ipairs(question.problems) do problem(message) end
  for _, message in ipairs(question.warnings) do quarto.log.warning(NAME .. ": " .. name .. ": " .. message) end
  local shuffle = oneOf(opts["shuffle"], "shuffle", {"true", "false", "keep-last"}, defaults.shuffle, problem)
  local partial = oneOf(opts["partial-credit"], "partial-credit", {"true", "false"}, tostring(defaults.partial), problem) == "true"
  local reason = oneOf(opts["reason"], "reason", {"auto", "true", "false"}, defaults.reason, problem)
  if #question.problems > 0 then return {} end  -- the render stops after the page's last exercise

  local stem = blocksOf(question.stem)
  local options, seen, revision = {}, {}, {}
  for _, option in ipairs(question.options) do
    local blocks = compact(blocksOf(option.text))
    local print = fingerprint(blocks)
    if seen[print] then problem("has the same option twice: `" .. option.text:match("^[^\n]*") .. "`.") end
    seen[print] = true
    local entry = {id = hash(print, 8), correct = option.correct, blocks = blocks, note = option.note and blocksOf(option.note) or nil}
    options[#options + 1] = entry
    revision[#revision + 1] = entry.id .. (entry.correct and "+" or "-")
  end
  if not html() then return printed(question, stem, options) end

  setup()
  -- A saved answer belongs to this question: its text, its options and how they are graded. Their order, the notes,
  -- the hints and the explanation can change without withdrawing it.
  table.sort(revision)
  local source = hash(quarto.json.encode({
    fingerprint(stem), revision, question.multiple and "multiple" or "single", question.multiple and partial, SCORING,
  }), 16)
  local saved = ctm.ui.exercise({component = NAME, id = opts["label"], block = el, source = source, save = opts["save"]})

  local data = {lang = lang, multiple = question.multiple, shuffle = shuffle, partial = question.multiple and partial,
    reason = reason == "true" or (reason == "auto" and feedbackOn), title = name, options = {}}
  for i, option in ipairs(options) do
    data.options[i] = {id = option.id, correct = option.correct, text = forAI(option.blocks)}
  end
  -- The policy name is checked whenever feedback is asked for, so that builds with and without AI feedback fail alike.
  local selection = feedbackWanted and ctm.feedback.selection(el, opts) or nil
  if feedbackOn then
    data.ai = {policySelection = selection, context = ctm.feedback.context(el, opts), contextText = opts["context-text"],
      task = forAI(stem), explanation = question.explanation ~= "" and forAI(blocksOf(question.explanation)) or nil}
    for i, option in ipairs(options) do data.options[i].note = option.note and forAI(option.note) or nil end
  end

  local out = pandoc.Blocks({})
  out:insert(pandoc.Div(stem, pandoc.Attr(id .. "-question", {NAME .. "-question"})))
  out:insert(raw('<fieldset class="' .. NAME .. '-options" aria-describedby="' .. id .. '-question"><legend>'
    .. escape(text(question.multiple and "chooseMany" or "chooseOne")) .. "</legend>"))
  for _, option in ipairs(options) do
    -- MathJax 3 and KaTeX leave a formula out of the name that screen readers get for the box.
    local label = hasMath(option.blocks) and (' aria-label="' .. escape(plain(option.blocks)) .. '"') or ""
    out:insert(raw('<div class="' .. NAME .. '-option" data-option="' .. option.id .. '"><label><input type="'
      .. (question.multiple and "checkbox" or "radio") .. '" name="' .. id .. '" value="' .. option.id .. '" autocomplete="off"' .. label
      .. '><span class="' .. NAME .. '-text">'))
    out:extend(option.blocks)
    out:insert(raw("</span></label></div>"))
  end
  out:insert(raw("</fieldset>"))
  for _, hint in ipairs(question.hints) do
    out:extend(pandoc.Blocks(ctm.ui.Div(pandoc.Div(blocksOf(hint), pandoc.Attr("", {"hint"})))))
  end
  if #question.hints > 0 then ctm.deps.html({name = "ctm-reveal", scripts = {"ui/ctm-reveal.js"}}) end
  for _, option in ipairs(options) do
    if option.note then
      out:insert(raw('<template class="' .. NAME .. '-note" data-option="' .. option.id .. '">'))
      out:extend(option.note)
      out:insert(raw("</template>"))
    end
  end
  if question.explanation ~= "" then
    out:insert(raw('<template class="' .. NAME .. '-explanation">'))
    out:extend(blocksOf(question.explanation))
    out:insert(raw("</template>"))
  end
  out:insert(raw("<noscript>" .. escape(text("noscript")) .. '</noscript>\n<script type="application/json" class="' .. NAME .. '-data">'
    .. scriptJson(data) .. "</script>"))
  return pandoc.Div(out, pandoc.Attr(id, {NAME .. "-cell"}, saved.attributes))
end

local function hasExercises(doc)
  local exercises = false
  doc.blocks:walk({CodeBlock = function(b) if isExercise(b) then exercises = true end end})
  return exercises
end

return {
  {Pandoc = function(doc)
    if quarto.doc.is_format("html") then ctm.settings.load(doc.meta) end
    lang = ctm.locale.resolve(NAME)
    if not html() then return nil end
    ctm.settings.declare(NAME, {"feedback", "shuffle", "partial-credit", "reason"})
    defaults.shuffle = ctm.settings.choice("choice-exercise", "shuffle", {"true", "false", "keep-last"}) or "true"
    defaults.partial = ctm.settings.bool("choice-exercise", "partial-credit", {default = false})
    defaults.reason = ctm.settings.choice("choice-exercise", "reason", {"auto", "true", "false"}) or "auto"
    local setting, origin = ctm.settings.choice("choice-exercise", "feedback", {"auto", "true", "false"})
    ctm.deps.requireUsed(doc, NAME)
    feedbackWanted = setting ~= "false" and hasExercises(doc)
    -- auto follows the build; true asks for it, and a build without AI feedback names the request in its message.
    if setting == "true" then
      feedbackOn = ctm.feedback.request(NAME, feedbackWanted, "feedback: true" .. (origin and (" in " .. origin) or ""))
    else feedbackOn = feedbackWanted and (ctm.feedback.enabled()) end
    needFeedback = feedbackWanted or ctm.deps.uses(doc)["ai-feedback"] == true
    return nil
  end},
  {Pandoc = function(doc) if html() then return ctm.progress.prepare(doc) end end},
  {Callout = function(c) if needFeedback and html() then return ctm.feedback.markCallout(c) end end},
  {Pandoc = function(doc) if needFeedback and html() then return ctm.feedback.prepare(doc) end end},
  {CodeBlock = render},
  {Pandoc = function(doc)
    if #problems > 0 then
      ctm.fail(NAME .. ": correct " .. (#problems == 1 and "this question" or "these questions") .. " in " .. ctm.source.pageName()
        .. ":\n  - " .. table.concat(problems, "\n  - "))
    end
    if html() then return ctm.ui.finalize(doc) end
  end},
}
