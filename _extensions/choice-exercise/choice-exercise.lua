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
--   * the notes and the explanation wait in <template> elements, which neither the page nor the site search shows.
--     Quarto finishes links and references only on the page itself, so each one also stands there, hidden and without
--     its text, and choice-exercise.js takes the finished one from there;
--   * which options are right stands in the exercise's JSON. A student who opens the page source can read it.
-- Other formats print the question with empty boxes.
local ctm = dofile(quarto.utils.resolve_path("ctm-bootstrap.lua"))("choice-exercise", {api = 6})
local questions = dofile(quarto.utils.resolve_path("question.lua"))
local formulas = dofile(quarto.utils.resolve_path("formula-text.lua"))

local NAME = "choice-exercise"
-- Part of the hash that ties a saved answer to its question. Raise it when the same choice is graded differently.
local SCORING = 1
-- How the AI reads formulas: \(x\) and \[x\]. Extensions that need attributes or raw HTML are off.
local AI_MARKDOWN = "markdown-tex_math_dollars+tex_math_single_backslash-raw_html-raw_attribute-raw_tex-fenced_divs-bracketed_spans"
  .. "-native_divs-native_spans-header_attributes-fenced_code_attributes-link_attributes-smart-citations"

local lang = "en"
local feedbackWanted, feedbackOn, needFeedback = false, false, false
local defaults = {shuffle = "true", partial = false, reason = "auto"}
local counter, ready, book = 0, false, false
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

-- The `#| key: value` lines at the top of the block; the rest is the question. After `#| key: |` the value goes on in
-- the indented `#|` lines below it, and after `#| key: >` they become one line, as in YAML.
local function parseOptions(source)
  local opts, body, top, open, between = {}, {}, true, nil, "\n"
  for line in (source:gsub("\r\n?", "\n") .. "\n"):gmatch("([^\n]*)\n") do
    -- A no-break space (Option+Space on a Mac) looks like a space.
    if line:match("^%s*#|") then line = line:gsub("\194\160", " ") end
    local more = open and (line:match("^%s*#|%s%s+(.-)%s*$") or line:match("^%s*#|%s*$") and "")
    local key, value = line:match("^%s*#|%s*(.-):%s*(.-)%s*$")
    if more then opts[open] = opts[open] .. (opts[open] ~= "" and between or "") .. more
    elseif top and key and value:match("^[|>][%+%-]?$") then
      opts[key], open, between = "", key, value:sub(1, 1) == "|" and "\n" or " "
    elseif top and key then
      open = nil
      opts[key] = value:match('^"(.*)"$') or value:match("^'(.*)'$") or value
    else
      open = nil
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

-- Shortcodes get their value only after this filter. Until then the author's own text stands for them.
local shortcodes = {}
local function isShortcode(e) return e.attributes["__quarto_custom_type"] == "Shortcode" end

-- Footnotes of a question whose text is not in the block: students would see `[^1]`.
local lost = {}

-- Markdown to blocks through Quarto. A heading becomes a bold line, so that it does not enter the table of contents.
local function blocksOf(markdown)
  local blocks = pandoc.Blocks(quarto.utils.string_to_blocks(markdown))
  local sources = {}
  -- A shortcode in the address of a link or an image is no element of its own.
  for source in markdown:gsub("%]%b()", "]"):gmatch("{{<.->}}") do sources[#sources + 1] = source end
  local function remember(e)
    if isShortcode(e) then shortcodes[e.attributes["__quarto_custom_id"]] = table.remove(sources, 1) or "{{< … >}}" end
  end
  blocks:walk({traverse = "topdown", Span = remember, Div = remember})
  blocks:walk({Str = function(s) for name in s.text:gmatch("%[%^[^%]%s]+%]") do lost[name] = true end end})
  return blocks:walk({
    Header = function(h)
      if not html() then return pandoc.Para({pandoc.Strong(h.content)}) end
      return pandoc.Div({pandoc.Para(h.content)}, pandoc.Attr("", {"choice-exercise-title"}))
    end,
  })
end

-- An option is read as the list item it is: `> 0`, `- 3` and `17. mai` are then text, a list below its first line is a
-- list, and an image alone is no figure with its description printed below it.
local function optionBlocks(markdown)
  if markdown:match("^```") or markdown:match("^~~~") then return blocksOf(markdown) end
  local blocks = blocksOf("- [ ] " .. markdown:gsub("\n([^\n])", "\n  %1"))
  local list = blocks[1]
  local first = #blocks == 1 and list.t == "BulletList" and #list.content == 1 and list.content[1][1]
  if not first or not (first.t == "Plain" or first.t == "Para") then return blocksOf(markdown) end
  local content = pandoc.Blocks(list.content[1])
  local words = pandoc.Inlines(first.content)
  -- The box is one sign, or [ ] as it was written when a block of HTML or TeX follows it.
  local box = pandoc.utils.stringify(pandoc.Inlines({words[1], words[2], words[3]}))
  if words[1] and words[1].t == "Str" and words[1].text == "☐" then words:remove(1)
  elseif box:match("^%[%s%]$") then for _ = 1, 3 do words:remove(1) end
  else return blocksOf(markdown) end
  if words[1] and words[1].t == "Space" then words:remove(1) end
  -- A single paragraph stands without its <p> beside the box.
  if #words == 0 and #content > 1 then content:remove(1)
  else content[1] = (first.t == "Plain" or #content == 1) and pandoc.Plain(words) or pandoc.Para(words) end
  return content
end

-- The blocks with shortcodes as the author wrote them, and with the description of a picture as its text.
local function written(blocks, markdown)
  local function source(e)
    if not isShortcode(e) then return nil end
    local text = shortcodes[e.attributes["__quarto_custom_id"]] or ""
    return markdown and pandoc.RawInline("markdown", text) or pandoc.Str(text)
  end
  return pandoc.Blocks(blocks):walk({Span = source, Div = function(e) local s = source(e) return s and pandoc.Plain({s}) end,
    Image = function(e)
      if #e.caption > 0 or not e.attributes["fig-alt"] then return nil end
      e.caption = pandoc.Inlines(e.attributes["fig-alt"])
      return e
    end})
end
local function forAI(blocks)
  return (pandoc.write(pandoc.Pandoc(written(blocks, true)), AI_MARKDOWN, {wrap_text = "none"}):gsub("%s+$", ""))
end
-- As plain text, with each formula as `formula` gives it.
local function plain(blocks, formula)
  local text = written(blocks):walk({Math = function(m) return pandoc.Str(formula(m.text)) end})
  return (pandoc.write(pandoc.Pandoc(text), "plain", {wrap_text = "none"}):gsub("%s+$", ""))
end
-- Each formula of an option as a screen reader should say it. One that cannot be read keeps its TeX.
local function spoken(blocks)
  local out = {}
  blocks:walk({traverse = "topdown", Math = function(m)
    local ok, words = pcall(formulas.text, m.text)
    out[#out + 1] = ok and words or m.text
  end})
  return out
end
local function readable(blocks) return plain(blocks, function(tex) return "\\(" .. tex .. "\\)" end) end

-- What some blocks say, without their layout: two options are the same when this is. Saved answers depend on it, so it
-- must not change with Pandoc's writers.
local function fingerprint(blocks)
  local function around(mark, closing)
    return function(e)
      local content = pandoc.Inlines({pandoc.Str(mark)})
      content:extend(e.content)
      content:insert(pandoc.Str(closing or mark))
      return content
    end
  end
  -- Two options can differ in their colour only.
  local function look(e)
    local style = table.concat(e.classes, ".") .. ";" .. (e.attributes.style or "")
    if style ~= ";" then return pandoc.Str("{" .. style .. "}") end
  end
  local marked = written(blocks):walk({
    Span = function(e) local s = look(e) return s and pandoc.Inlines({s, table.unpack(e.content)}) end,
    Div = function(e) local s = look(e) return s and pandoc.Blocks({pandoc.Plain({s}), table.unpack(e.content)}) end,
    Strong = around("**"), Emph = around("*"), Underline = around("_"), SmallCaps = around("^^"), Strikeout = around("~~"),
    Superscript = around("^"), Subscript = around("~"),
    Quoted = function(e) return around(e.quotetype == "SingleQuote" and "'" or '"')(e) end,
    Link = function(e) return around("[", "](" .. e.target .. ")")(e) end,
  })
  local out = {}
  local function put(value) out[#out + 1] = value end
  -- In code every space and every line break counts.
  local function code(e) put("`" .. e.text:gsub("%s", function(space) return "\\" .. space:byte() end) .. "`") end
  marked:walk({
    traverse = "topdown",
    Str = function(e) put(e.text) end, Space = function() put(" ") end, SoftBreak = function() put(" ") end,
    LineBreak = function() put(" ") end, Math = function(e) put("$" .. e.text .. "$") end,
    Code = code, CodeBlock = code,
    Image = function(e) put("![" .. e.src .. "]") end, RawInline = function(e) put(e.text) end,
    RawBlock = function(e) put(e.text) end, Para = function() put(" ") end, Plain = function() put(" ") end,
  })
  return (table.concat(out):gsub("%s+", " "):match("^%s*(.-)%s*$"))
end
local function hash(value, length) return pandoc.utils.sha1(value):sub(1, length) end
-- What waits in a <template>. Quarto does not finish it there, so this does: footnotes would stand at the end of the
-- page for everyone, tables would lose their style, and links to pages and references to other chapters their target.
-- `references` collects the last two for the page. In a book the list of sources stands in a chapter of its own.
local function hidden(blocks, references)
  local function reference(content, copy)
    if #references > 0 then copy = {pandoc.Space(), table.unpack(copy)} end
    references[#references + 1] = pandoc.Span(copy, pandoc.Attr("", {}, {["data-choice-reference"] = tostring(#references + 1)}))
    return pandoc.Span(content, pandoc.Attr("", {}, {["data-choice-reference"] = tostring(#references)}))
  end
  return blocks:walk({Note = function(note)
    local content = pandoc.Inlines({pandoc.Space(), pandoc.Str("(")})
    content:extend(pandoc.utils.blocks_to_inlines(note.content))
    content:insert(pandoc.Str(")"))
    return content
  end}):walk({
    Table = function(t) t.classes:insert("table"); return t end,
    Link = function(link)
      if link.target:match("^#") or link.target:match("^//") or link.target:match("^%a[%w%+%-%.]*:") then return nil end
      return reference({link}, {pandoc.Link({}, link.target)})
    end,
    Cite = function(cite)
      if not book and not cite.citations[1].id:match("^%a+%-") then return nil end
      return reference({cite}, {cite})
    end,
  })
end
local noteReferences = pandoc.Blocks({})
local function template(kind, option, blocks)
  local out = pandoc.Blocks({raw('<template class="' .. NAME .. "-" .. kind .. '"' .. (option and (' data-option="' .. option .. '"') or "") .. ">")})
  out:extend(blocks)
  out:insert(raw("</template>"))
  return out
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
local function printed(question, stem, options, id)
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
  if quarto.doc.is_format("latex") then out = pandoc.Blocks({pandoc.Div(out)}) end
  return pandoc.Div(out, pandoc.Attr(id))
end

-- Quarto numbers a block with such an id itself, and stops with an internal error when a filter makes one.
local THEOREMS = {thm = true, lem = true, cor = true, prp = true, cnj = true, def = true, exm = true, exr = true}

-- Options that authors of other extensions may write as attributes of the block.
local OPTIONS = {label = true, shuffle = true, reason = true, save = true, ["partial-credit"] = true}

local function render(el)
  if not isExercise(el) then return nil end
  counter = counter + 1
  local id = NAME .. "-" .. counter
  local opts, body = parseOptions(el.text)
  local name = opts["label"] ~= "" and opts["label"] or id
  local known = #problems
  local function problem(message) problems[#problems + 1] = name .. " " .. message end
  warnUnknownOptions(opts, name)
  for key in pairs(el.attributes) do
    if OPTIONS[key] then
      quarto.log.warning(NAME .. ": " .. name .. ": `" .. key .. "` on the first line of the block is ignored. Write `#| " .. key .. ": …` below it.")
    end
  end

  lost = {}
  local question = questions.read(body)
  local policy = opts["feedback-policy"]
  if feedbackWanted and policy and policy ~= "" and not ctm.settings.policies().names[policy] then
    problem("has `#| feedback-policy: " .. policy .. "`, and there is no policy with this name.")
  end
  if THEOREMS[el.identifier:match("^(%a+)%-") or ""] then
    problem("has the id `#" .. el.identifier .. "`, which Quarto numbers itself. Put `::: {#" .. el.identifier .. "}` and `:::` around the block instead.")
  end
  for _, message in ipairs(question.problems) do problem(message) end
  for _, message in ipairs(question.warnings) do quarto.log.warning(NAME .. ": " .. name .. ": " .. message) end
  local shuffle = oneOf(opts["shuffle"], "shuffle", {"true", "false", "keep-last"}, defaults.shuffle, problem)
  local partial = oneOf(opts["partial-credit"], "partial-credit", {"true", "false"}, tostring(defaults.partial), problem) == "true"
  local reason = oneOf(opts["reason"], "reason", {"auto", "true", "false"}, defaults.reason, problem)
  local save = oneOf(opts["save"], "save", {"true", "false"}, nil, problem)
  if #problems > known then return {} end  -- the render stops after the page's last exercise

  local stem = blocksOf(question.stem)
  local options, seen, revision = {}, {}, {}
  for _, option in ipairs(question.options) do
    local blocks = optionBlocks(option.text)
    local print = fingerprint(blocks)
    if seen[print] then problem("has the same option twice: `" .. option.text:match("^[^\n]*") .. "`.") end
    seen[print] = true
    local entry = {id = hash(print, 8), correct = option.correct, blocks = blocks, note = option.note and blocksOf(option.note) or nil}
    options[#options + 1] = entry
    revision[#revision + 1] = entry.id .. (entry.correct and "+" or "-")
  end
  if #problems > known then return {} end
  if not html() then return printed(question, stem, options, el.identifier) end

  setup()
  -- A saved answer belongs to this question: its text, its options and how they are graded. Their order, the notes,
  -- the hints and the explanation can change without withdrawing it.
  table.sort(revision)
  local source = hash(quarto.json.encode({
    fingerprint(stem), revision, question.multiple and "multiple" or "single", question.multiple and partial, SCORING,
  }), 16)
  local saved = ctm.ui.exercise({component = NAME, id = opts["label"], block = el, source = source, save = save})

  local data = {lang = lang, multiple = question.multiple, shuffle = shuffle, partial = question.multiple and partial,
    reason = reason == "true" or (reason == "auto" and feedbackOn), title = name, options = {}}
  local readings = {}
  for i, option in ipairs(options) do
    data.options[i] = {id = option.id, correct = option.correct, text = forAI(option.blocks)}
    -- What a student reads in an export or beside a changed question: the text without Markdown's escapes.
    local text = readable(option.blocks)
    if text ~= data.options[i].text and not readings[text] then data.options[i].plain = text end
    readings[text] = true  -- options that differ only in emphasis keep their Markdown
    local formulasOf = spoken(option.blocks)
    if #formulasOf > 0 then data.options[i].formulas = formulasOf end
  end
  if feedbackOn then
    local sent = {question.stem, question.explanation}  -- hints are not sent
    for _, option in ipairs(question.options) do sent[#sent + 1] = option.text .. (option.note or "") end
    if table.concat(sent):find("{{<", 1, true) then
      quarto.log.warning(NAME .. ": " .. name .. ": the question has a shortcode. Students see its value, but AI feedback gets only the shortcode.")
    end
  end
  local explanation = blocksOf(question.explanation)
  -- The policy name is checked whenever feedback is asked for, so that builds with and without AI feedback fail alike.
  local selection = feedbackWanted and ctm.feedback.selection(el, opts) or nil
  if feedbackOn then
    data.ai = {policySelection = selection, context = ctm.feedback.context(el, opts), contextText = opts["context-text"],
      task = forAI(stem), explanation = #explanation > 0 and forAI(explanation) or nil}
    for i, option in ipairs(options) do data.options[i].note = option.note and forAI(option.note) or nil end
  end

  local out = pandoc.Blocks({})
  out:insert(pandoc.Div(stem, pandoc.Attr(id .. "-question", {NAME .. "-question"})))
  out:insert(raw('<fieldset class="' .. NAME .. '-options" aria-describedby="' .. id .. '-question"><legend>'
    .. escape(text(question.multiple and "chooseMany" or "chooseOne")) .. "</legend>"))
  for _, option in ipairs(options) do
    out:insert(raw('<div class="' .. NAME .. '-option" data-option="' .. option.id .. '"><label><input type="'
      .. (question.multiple and "checkbox" or "radio") .. '" name="' .. id .. '" value="' .. option.id .. '" autocomplete="off"><span class="' .. NAME .. '-text">'))
    out:extend(option.blocks)
    out:insert(raw("</span></label></div>"))
  end
  out:insert(raw("</fieldset>"))
  for _, hint in ipairs(question.hints) do
    out:extend(pandoc.Blocks(ctm.ui.Div(pandoc.Div(blocksOf(hint), pandoc.Attr("", {"hint"})))))
  end
  if #question.hints > 0 then ctm.deps.html({name = "ctm-reveal", scripts = {"ui/ctm-reveal.js"}}) end
  local references = {}
  for _, option in ipairs(options) do
    if option.note then out:extend(template("note", option.id, hidden(option.note, references))) end
  end
  if #explanation > 0 then out:extend(template("explanation", nil, hidden(explanation, references))) end
  local cellId = el.identifier ~= "" and el.identifier or id
  if #references > 0 then
    noteReferences:insert(pandoc.Div({pandoc.Plain(references)}, pandoc.Attr("", {NAME .. "-references"},
      {hidden = "hidden", ["data-choice-owner"] = cellId})))
  end
  out:insert(raw("<noscript>" .. escape(text("noscript")) .. '</noscript>\n<script type="application/json" class="' .. NAME .. '-data">'
    .. scriptJson(data) .. "</script>"))
  for footnote in pairs(lost) do
    quarto.log.warning(NAME .. ": " .. name .. ": the text of the footnote `" .. footnote .. "` is not in the block. Write `" .. footnote .. ": …` inside it.")
  end
  local attributes = {}
  for key, value in pairs(saved.attributes) do attributes[#attributes + 1] = {key, value} end
  table.sort(attributes, function(a, b) return a[1] < b[1] end)  -- the same page gives the same HTML in every build
  return pandoc.Div(out, pandoc.Attr(cellId, {NAME .. "-cell"}, attributes))
end

-- ctm.settings reads the settings for web pages only. A printed question follows the same keys.
local function printedLanguage(meta)
  for _, section in ipairs({NAME, "ctm-assessment"}) do
    local own = type(meta[section]) == "table" and meta[section].lang
    if own then return ctm.locale.language(NAME, pandoc.utils.stringify(own)) end
  end
  return ctm.locale.resolve(NAME)
end

local function hasExercises(doc)
  local exercises = false
  doc.blocks:walk({CodeBlock = function(b) if isExercise(b) then exercises = true end end})
  return exercises
end

return {
  {Pandoc = function(doc)
    ctm.settings.load(doc.meta)
    lang = html() and ctm.locale.resolve(NAME) or printedLanguage(doc.meta)
    book = doc.meta.book ~= nil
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
    if html() then
      if #noteReferences > 0 then
        -- Pandoc and Quarto can finish these AST links outside the main text
        -- that the website indexes.
        local includes = doc.meta["include-after"]
        if pandoc.utils.type(includes) ~= "List" then includes = pandoc.MetaList(includes and {includes} or {}) end
        includes:insert(pandoc.MetaBlocks(noteReferences))
        doc.meta["include-after"] = includes
      end
      return ctm.ui.finalize(doc)
    end
  end},
}
