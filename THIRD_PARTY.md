# Credits and third-party software

The [MIT license](LICENSE) applies to the original selrotiUX-by-neupane code. Third-party components retain their own notices and terms.

## Included software

- The optional Local Connect terminal uses [wsproto 1.3.2](https://pypi.org/project/wsproto/1.3.2/) by Benno Rice and contributors. The bundled copy uses relative imports for h11. See its [MIT notice](selrotiux/connect/wsproto/LICENSE.txt).

- Local Connect includes [h11 0.16.0](https://pypi.org/project/h11/0.16.0/), the HTTP/1.1 protocol library by Nathaniel J. Smith and other contributors. Imports in its package initializer are relative for bundling. See the [MIT notice](selrotiux/connect/h11/LICENSE.txt).

- [xterm.js 5.5.0](https://github.com/xtermjs/xterm.js/tree/5.5.0) powers the interactive terminal. Copyright belongs to the xterm.js authors, SourceLair Private Company and Christopher Jeffrey. The bundled JavaScript and CSS are accompanied by the [upstream MIT notice](selrotiux/web/xterm.LICENSE).
- The offline installer includes the unchanged [termuxgui 0.1.6 Python wheel](https://pypi.org/project/termuxgui/0.1.6/) by Tarek Sander. Its Python source and license ship in the wheel under the [Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/). See the [upstream source and documentation](https://github.com/tareksander/termux-gui-python-bindings). The wheel digest is pinned in [requirements.txt](requirements.txt).

## Installed separately

Thanks to the maintainers and contributors of [Termux](https://github.com/termux/termux-app), [Termux:GUI](https://github.com/termux/termux-gui), [Termux:Widget](https://github.com/termux/termux-widget), [Termux:API](https://github.com/termux/termux-api), [PRoot-Distro](https://github.com/termux/proot-distro), [Python](https://www.python.org/), [Git](https://git-scm.com/) and [Node.js](https://nodejs.org/). Their apps, packages and runtimes are distributed separately. The Android WebView is provided by the device.

This is an independent community project. Naming an integration does not imply endorsement.
