-- order-exercise: steps to put in order, written as a numbered list (AGPL-3.0-or-later).
--
--   ```{.order-exercise}
--   #| label: solve-linear
--   Solve $2x+3=7$. Put the steps in order.
--
--   > A hint: a quote above the list.
--
--   1. Write down the equation.
--   2. Subtract 3 on both sides.
--   3. Divide both sides by 2.
--   - Multiply both sides by 2.          a bullet: a step that does not belong
--
--   An explanation: text below the list.
--   ```
--
-- A short form of the drag-and-drop input of math-exercise, and quizdown's way to write such a question. This filter runs
-- before the components (_extension.yml of ctm-assessment) and writes the long form for them: a math-exercise block with a
-- .parsons list and its answer, then ::: {.hint} and ::: {.solution}. math-exercise shows, checks and explains the answer.
-- A page shows a .parsons list as it is written, so the steps are mixed here: the same way at every build, and never in
-- the right order. question.lua reads the block. Other formats print the mixed steps, each with a line for its number.
local ctm = dofile(quarto.utils.resolve_path("ctm-bootstrap.lua"))("choice-exercise", {api = 7})
local questions = dofile(quarto.utils.resolve_path("question.lua"))

local NAME = "order-exercise"
-- The list says what these options would say.
local TAKEN = {answer = true, depends = true, compare = true, mode = true, tests = true, variables = true, pool = true}
-- What math-exercise does not show inside an exercise, by Pandoc's name for it.
local OTHER = {Image = "an image", Figure = "an image", Link = "a link", Note = "a footnote", Cite = "a reference", CodeBlock = "a code block",
  BulletList = "a list", OrderedList = "a list", DefinitionList = "a list", Table = "a table", Div = "a ::: block", BlockQuote = "a quote",
  RawInline = "HTML", RawBlock = "HTML", Superscript = "text between ^ signs", Subscript = "text between ~ signs", HorizontalRule = "a line"}
-- The name of the input, which screen readers and AI feedback get.
local STEPS = {en = "steps", de = "Schritte", nb = "trinn", nn = "steg"}
-- Quarto numbers a block with such an id itself, and stops with an internal error when a filter makes one.
local THEOREMS = {thm = true, lem = true, cor = true, prp = true, cnj = true, def = true, exm = true, exr = true}
local counter, problems, input = 0, {}, STEPS.en
local mathOptions

local function isExercise(b) return b.classes:includes(NAME) or b.classes:includes("{" .. NAME .. "}") end

-- Markdown in the smaller Markdown of an exercise: bold, italics, code and formulas. Returns nil and the name of the first
-- thing that an exercise would show as it was typed.
local function exerciseMarkdown(markdown, step)
  if markdown:find("{{<", 1, true) then return nil, "a shortcode" end
  local other = nil
  local function inlines(list)
    local out = {}
    for i, e in ipairs(list) do
      if e.t == "Str" then out[#out + 1] = (e.text:gsub("[%*`%$]", "\\%0"))
      elseif e.t == "Space" or e.t == "SoftBreak" then out[#out + 1] = " "
      elseif e.t == "LineBreak" then out[#out + 1] = "\n"
      elseif e.t == "Emph" then
        local before, after = list[i - 1], list[i + 1]
        if before and before.t == "Str" and before.text:match("%w$") or after and after.t == "Str" and after.text:match("^%w") then
          other = other or "italics inside a word"
        end
        out[#out + 1] = "*" .. inlines(e.content) .. "*"
      elseif e.t == "Strong" then out[#out + 1] = "**" .. inlines(e.content) .. "**"
      elseif e.t == "Math" then
        out[#out + 1] = e.mathtype == "DisplayMath" and "\\[" .. e.text .. "\\]" or "\\(" .. e.text .. "\\)"
      elseif e.t == "Code" and not e.text:find("`", 1, true) then out[#out + 1] = "`" .. e.text .. "`"
      elseif e.t == "RawInline" and e.format == "tex" then out[#out + 1] = e.text
      else other = other or (e.t == "Code" and "code with a ` in it") or OTHER[e.t] or "formatting other than bold, italics and code" end
    end
    return table.concat(out)
  end
  local parts = {}
  local blocks = pandoc.read(step and "- " .. markdown:gsub("\n", "\n  ") or markdown, "markdown-smart+tex_math_single_backslash").blocks
  if step then blocks = blocks[1].content[1] end
  for _, block in ipairs(blocks) do
    if block.t == "Para" or block.t == "Plain" or block.t == "Header" then parts[#parts + 1] = inlines(block.content)
    elseif block.t == "RawBlock" and block.format == "tex" then parts[#parts + 1] = block.text
    else other = other or OTHER[block.t] or "a block" end
  end
  if other then return nil, other end
  return table.concat(parts, "\n\n"), #parts
end

-- The steps in an order that depends on their text only.
local function mixed(steps)
  local all, out, last, sorted = {}, {}, 0, true
  for i, step in ipairs(steps) do all[i] = step.text end
  local seed = table.concat(all, "\n")
  for i, step in ipairs(steps) do out[i] = {step = step, number = i, place = pandoc.utils.sha1(seed .. "\0" .. step.text)} end
  table.sort(out, function(a, b) return a.place < b.place end)
  for _, entry in ipairs(out) do
    if entry.step.correct then
      sorted = sorted and entry.number > last
      last = entry.number
    end
  end
  local list = {}
  for i, entry in ipairs(out) do list[sorted and #out + 1 - i or i] = entry.step end
  return list
end

local function short(text)
  if (utf8.len(text) or #text) > 50 then text = text:sub(1, (utf8.offset(text, 48) or 48) - 1) .. "…" end
  return "`" .. text .. "`"
end

-- The math-exercise filter checks options on web pages. Printed lists bypass it.
local function warnUnknownOptions(keys, name)
  if mathOptions == nil then
    local folder = ctm.deps.folder("math-exercise")
    local file = folder and io.open(pandoc.path.join({folder, "options.yml"}), "r")
    mathOptions = file and file:read("*a") or ""
    if file then file:close() end
  end
  for _, option in ipairs(dofile(quarto.utils.resolve_path("option-names.lua")).unknown(keys, mathOptions)) do
    quarto.log.warning(NAME .. ": " .. name .. ": `#| " .. option.name .. "` is not an option of math-exercise"
      .. (option.suggestion and (" (did you mean `" .. option.suggestion .. "`?)") or "") .. " and is ignored.")
  end
end

local function render(el)
  if not isExercise(el) then return nil end
  counter = counter + 1
  -- The `#|` lines at the top go to math-exercise as they are.
  local options, body, name = {}, {}, NAME .. "-" .. counter
  local taken, keys, literal = {}, {}, false
  for line in (el.text:gsub("\r\n?", "\n") .. "\n"):gmatch("([^\n]*)\n") do
    if #body == 0 and line:match("^%s*#|") then
      line = line:gsub("\194\160", " "):gsub("^%s+", "")
      local key, value
      if not (literal and (line:match("^#|   ") or line:match("^#|%s*$"))) then
        key, value = line:match("^#|%s*(.-):%s*(.-)%s*$")
        literal = value == "|"
      end
      if key == "label" and value ~= "" then name = value:match('^"(.*)"$') or value:match("^'(.*)'$") or value end
      if key then
        keys[key] = true
        if TAKEN[key] then taken[#taken + 1] = key end
      end
      options[#options + 1] = line
    elseif #body > 0 or line:match("%S") then body[#body + 1] = line end
  end
  local known = #problems
  local function problem(message) problems[#problems + 1] = name .. " " .. message end
  for _, key in ipairs(taken) do
    problem("has `#| " .. key .. ":`. The numbered list gives the answer. To set more yourself, write a .parsons list in a math-exercise block.")
  end

  if THEOREMS[el.identifier:match("^(%a+)%-") or ""] then
    problem("has the id `#" .. el.identifier .. "`, which Quarto numbers itself. Put `::: {#" .. el.identifier .. "}` and `:::` around the block instead.")
  end
  local question = questions.read(table.concat(body, "\n"), true)
  for _, message in ipairs(question.problems) do problem(message) end
  local stem, other = exerciseMarkdown(question.stem)
  if not stem and #question.options > 0 then problem("has " .. other .. " in the question, which a drag-and-drop exercise does not show. Put it above the block.") end
  local field = stem and (stem:match("_%[") or stem:match("%f[%w]vec%[") or stem:match("%f[%w]mat[%[{]"))
  if field then problem("has `" .. field .. "` in the question, which starts an answer field of math-exercise. Put it above the block.") end
  local steps, answer = {}, {}
  for i, step in ipairs(question.options) do
    local text, count = exerciseMarkdown(step.text, true)
    if not text then
      problem("has " .. count .. " in the step " .. short(step.text:match("^[^\n]*")) .. ". A step can hold text, formulas, code between ` signs, bold and italics.")
    elseif count > 1 then problem("has a step of several paragraphs, " .. short(step.text:match("^[^\n]*")) .. ". Write each step as one.") end
    steps[i] = {key = "s" .. i, correct = step.correct, text = step.text, short = text and text:gsub("\n", " ")}
    if step.correct then answer[#answer + 1] = "s" .. i end
  end
  if #problems > known then return {} end  -- the render stops after the page's last exercise
  steps = mixed(steps)

  if not quarto.doc.is_format("html:js") then
    warnUnknownOptions(keys, name)
    local list = {}
    for i, step in ipairs(steps) do
      local blocks = pandoc.Blocks(quarto.utils.string_to_blocks(step.text))
      local content = pandoc.Inlines({pandoc.Str("____"), pandoc.Space()})
      content:extend(blocks[1].content)
      list[i] = {pandoc.Plain(content)}
    end
    local out = pandoc.Blocks(quarto.utils.string_to_blocks(question.stem)):walk({Header = function(h) return pandoc.Para({pandoc.Strong(h.content)}) end})
    out:insert(pandoc.BulletList(list))
    if quarto.doc.is_format("latex") then out = pandoc.Blocks({pandoc.Div(out)}) end
    return pandoc.Div(out, pandoc.Attr(el.identifier))
  end

  local lines = options
  lines[#lines + 1] = "#| answer: [" .. table.concat(answer, ", ") .. "]"
  lines[#lines + 1] = stem
  lines[#lines + 1] = "\n::: {.parsons #" .. input .. "}"
  for _, step in ipairs(steps) do lines[#lines + 1] = "- " .. step.key .. ": " .. step.short end
  lines[#lines + 1] = ":::"
  local classes = el.classes:map(function(class) return class:gsub("order%-exercise", "math-exercise"), nil end)
  local out = pandoc.Blocks({pandoc.CodeBlock(table.concat(lines, "\n"), pandoc.Attr(el.identifier, classes, el.attributes))})
  for _, hint in ipairs(question.hints) do
    out:insert(pandoc.Div(quarto.utils.string_to_blocks(hint), pandoc.Attr("", {"hint"})))
  end
  if question.explanation ~= "" then
    -- Quarto has read its .solution blocks by now, so this one is made as it makes them. ctm-libs folds it.
    out:insert((quarto.Proof({type = "Solution", div = pandoc.Div(quarto.utils.string_to_blocks(question.explanation), pandoc.Attr("", {"solution"}))})))
  end
  -- One block for Quarto, which gives each block in a layout a place of its own. The exercise has the id too, because
  -- math-exercise knows it by that when it has no label; the page keeps only this one.
  return pandoc.Div(out, pandoc.Attr(el.identifier))
end

return {
  {Pandoc = function(doc)
    local found = false
    doc.blocks:walk({CodeBlock = function(b) found = found or isExercise(b) end})
    if found then
      ctm.settings.load(doc.meta)
      input = STEPS[ctm.locale.resolve("math-exercise")] or STEPS.en
    end
  end},
  {CodeBlock = render},
  {Pandoc = function()
    if #problems > 0 then
      ctm.fail(NAME .. ": correct " .. (#problems == 1 and "this question" or "these questions") .. " in " .. ctm.source.pageName()
        .. ":\n  - " .. table.concat(problems, "\n  - "))
    end
  end},
}
