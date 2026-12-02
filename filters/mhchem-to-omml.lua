-- filters/mhchem-to-omml.lua
-- Convierte expresiones \ce{...} a LaTeX matemático estándar compatible con
-- el conversor OMML de Pandoc únicamente al compilar a DOCX o PPTX,
-- manteniendo intacto \ce{...} en los archivos fuente (.qmd) y en HTML/Reveal.js.

local function convert_mhchem_inner(s)
  -- Flechas de reacción (escapar '-' en patrones de Lua con '%-')
  s = s:gsub("<%->", " \\rightleftharpoons ")
  s = s:gsub("%->", " \\rightarrow ")
  s = s:gsub("<%-", " \\leftarrow ")

  -- Pre-superíndices y subíndices nuclídicos: ^{A}_{Z}X o ^{A}_{Z}
  s = s:gsub("%^(%b{})_(%b{})", "{}^%1_%2")
  s = s:gsub("_(%b{})%^(%b{})", "{}_%1^%2")

  -- Cargas explícitas en llaves o estilo mhchem: ^{2+}, ^2+, ^3-, etc.
  s = s:gsub("%^(%b{})", "^%1")
  s = s:gsub("%^(%d+[%+%-])", "^{%1}")

  -- Iones poliatómicos con subíndice + carga simple sin '^': SbF6-, IO3-, NH4+
  s = s:gsub("([A-Za-z%)%]])(%d+)([%+%-])(%s)", "%1_{%2}^{%3}%4")
  s = s:gsub("([A-Za-z%)%]])(%d+)([%+%-])$", "%1_{%2}^{%3}")

  -- Cargas simples al final de símbolo/especie: Na+, Cl-, e-, p+, H+
  s = s:gsub("([A-Za-z%)%]])([%+%-])(%s)", "%1^{%2}%3")
  s = s:gsub("([A-Za-z%)%]])([%+%-])$", "%1^{%2}")

  -- Subíndices estequiométricos pegados a letras: H2O, CO2, H2 -> H_{2}O
  s = s:gsub("([A-Za-z%)%]])(%d+)", "%1_{%2}")

  -- Envolver símbolos químicos (letras) en \mathrm{...} sin tocar comandos \cmd
  local out = {}
  local i = 1
  local n = #s
  while i <= n do
    local c = s:sub(i, i)
    if c == "\\" then
      local j = i + 1
      while j <= n and s:sub(j, j):match("[A-Za-z]") do
        j = j + 1
      end
      table.insert(out, s:sub(i, j - 1))
      i = j
    elseif c:match("[A-Za-z]") then
      local j = i
      while j <= n and s:sub(j, j):match("[A-Za-z]") do
        j = j + 1
      end
      table.insert(out, "\\mathrm{" .. s:sub(i, j - 1) .. "}")
      i = j
    else
      table.insert(out, c)
      i = i + 1
    end
  end
  return table.concat(out)
end

function Math(el)
  if FORMAT ~= "docx" and FORMAT ~= "pptx" and FORMAT ~= "typst" then
    return nil
  end
  if not el.text:find("\\ce{", 1, true) then
    return nil
  end
  local replaced = el.text:gsub("\\ce(%b{})", function(braced)
    local inner = braced:sub(2, -2)
    return convert_mhchem_inner(inner)
  end)
  el.text = replaced
  return el
end
