-- Shows the exact source of every live example directly under it.
--
-- The documentation has one rule: an example runs on the page and its source is right below, so
-- what you read is what runs. This filter runs before the package's filters (see _quarto.yml), so it
-- sees the block as the author wrote it. It adds, under each block:
--   * a ```{.math-exercise}, ```{.py-exercise}, ```{.choice-exercise}, ```{.order-exercise}, ```{.pyodide-python} (or the older ```{math-exercise}, ```{pyodide-python}), ```{.stack-question} or ```{.jsxgraph} block,
--     shown with the same id, classes and attributes (Pandoc keeps no order between them: the class comes first, then the other
--     classes, the id and the key="value" pairs)
--   * a ::: {.example-file src="_examples/policy.yml" lang="yaml"} div, which becomes the file's text
--     (policy YAML, .py files and whole activities that an example needs; src is a path from the project root; an include is a path from the page).
--     An example with more than one block (an exercise with its hint and solution, a note, tabs) is written
--       ::: {.example-file src="_examples/NAME.qmd" lang="markdown"}
--       {{< include ../_examples/NAME.qmd >}}
--       :::
--     The page shows the example, then the whole file under it. Nothing inside the div gets a panel of its own.
-- An activity (::: {.ai-feedback}) is not shown from the page: the page keeps it in _examples/NAME.qmd, runs it with
--   {{< include ../_examples/NAME.qmd >}}
-- and shows it with an example-file div (lang="markdown") that names the same file. The text shown is then the file itself, byte
-- for byte, and not Pandoc's re-writing of it. The filter adds no source of its own inside an activity.
-- The source is a plain code block, so Quarto gives it a copy button. HTML output only.
local EXERCISES = {'math-exercise', 'py-exercise', 'choice-exercise', 'order-exercise', 'pyodide-python'}
local CLASSES = {'stack-question', 'jsxgraph'}

local function label(text)
  return pandoc.Para({pandoc.Strong({pandoc.Str(text)})})
end

local function source_block(markdown, language)
  local block = pandoc.CodeBlock(markdown, pandoc.Attr('', {language or 'markdown'}))
  return pandoc.Div({label('Source of this example. Copy it into your own page.'), block}, pandoc.Attr('', {'example-source', 'ai-feedback-ignore'}))
end

-- A fence long enough that it cannot end inside the text.
local function fenced(opening, text)
  local longest = 0
  for ticks in text:gmatch('`+') do longest = math.max(longest, #ticks) end
  local fence = string.rep('`', math.max(3, longest + 1))
  return fence .. opening .. '\n' .. text .. '\n' .. fence
end

-- The opening of a block as the author wrote it: its class first, then other classes, the id and key="value" pairs.
local function attributes_of(el, first)
  local args = {'.' .. first}
  for _, class in ipairs(el.classes) do if class ~= first then table.insert(args, '.' .. class) end end
  if el.identifier ~= '' then table.insert(args, '#' .. el.identifier) end
  -- A backslash, then a quote, is escaped, so that Pandoc reads the shown value back as the same value.
  for key, value in pairs(el.attributes) do table.insert(args, key .. '="' .. tostring(value):gsub('\\', '\\\\'):gsub('"', '\\"') .. '"') end
  return '{' .. table.concat(args, ' ') .. '}'
end

local function opening_of(el)
  for _, name in ipairs(EXERCISES) do
    -- The older form {math-exercise} (and the Pyodide cell) is a class with braces in its name.
    if el.classes:includes('{' .. name .. '}') then return '{' .. name .. '}' end
    if el.classes:includes(name) then
      -- The dot form {.math-exercise} or {.pyodide-python} keeps whatever else the author put on the line.
      return attributes_of(el, name)
    end
  end
  for _, name in ipairs(CLASSES) do
    if el.classes:includes(name) then return attributes_of(el, name) end
  end
end

local function code(el)
  if not quarto.doc.is_format('html') then return nil end
  local opening = opening_of(el)
  if not opening then return nil end
  return {el, source_block(fenced(opening, el.text))}
end

-- The panel of an example-file div: the file's text. A markdown file (an example to copy into a page) gets the usual label; any other
-- file (a policy YAML, a .py file) is labelled with its name.
local function file_panel(el)
  local path = el.attributes['src']
  assert(path, 'example-file needs src="path from the project root"')
  local base = quarto.project.directory or pandoc.path.directory(quarto.doc.input_file)
  local file = io.open(pandoc.path.join({base, path}), 'rb')
  assert(file, 'example-file: cannot read ' .. path)
  local text = file:read('*a'); file:close()
  local head = el.attributes['lang'] == 'markdown' and label('Source of this example. Copy it into your own page.')
    or label('File ' .. pandoc.path.filename(path))
  return pandoc.Div({head, pandoc.CodeBlock((text:gsub('\n$', '')), pandoc.Attr('', {el.attributes['lang'] or 'text'}))},
    pandoc.Attr('', {'example-source', 'ai-feedback-ignore'}))
end

local function div(el)
  if not quarto.doc.is_format('html') then return nil end
  if el.classes:includes('example-file') then
    if #el.content == 0 then return file_panel(el) end
    -- The div holds the live example (the page includes the file inside it): show it, then the file. false: do not look inside,
    -- so no exercise in it gets a panel of its own. The panel is the whole file, hints, solutions, notes and all.
    -- An empty example-file div inside it (a policy file the example needs) still becomes its panel.
    local inner = pandoc.Div(el.content):walk({Div = function(d)
      if d.classes:includes('example-file') and #d.content == 0 then return file_panel(d) end
    end})
    local blocks = pandoc.List(inner.content)
    blocks:insert(file_panel(el))
    return blocks, false
  end
  if el.classes:includes('ai-feedback') then
    -- false: do not look inside, so a fenced exercise in the activity gets no source block of its own;
    -- the activity's source is the example-file that sits next to its include
    return el, false
  end
end

return {{traverse = 'topdown', CodeBlock = code, Div = div}}
