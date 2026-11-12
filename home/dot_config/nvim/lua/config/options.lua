-- Omarchy ships config/remote_clipboard.lua next to this file. It routes copies to
-- Wayland, tmux, and herdr panes. Guarded so the profile still loads without it.
local ok, remote_clipboard = pcall(require, "config.remote_clipboard")
if ok then
  remote_clipboard.setup()
end

-- Omarchy's own options.lua turns both of these off. This file replaces it.
vim.opt.relativenumber = true
vim.g.autoformat = true

-- The colorscheme comes from Omarchy: lua/plugins/theme.lua links to the active theme.
vim.o.laststatus = 3
vim.o.winborder = "rounded"
