import { defineConfig } from 'vitepress'

export default defineConfig({
  base: process.env.VITEPRESS_BASE || '/proust/',
  lang: 'zh-CN',
  title: '追忆似水年华',
  description: '马塞尔·普鲁斯特《追忆似水年华》全七卷中文文学译本（CC BY-NC-SA 4.0）',
  cleanUrls: true,
  themeConfig: {
    siteTitle: '追忆似水年华',
    nav: [
    {
        "text": "首页",
        "link": "/"
    },
    {
        "text": "第一卷 · 在斯万家那边",
        "link": "/vol01/v01_u01"
    },
    {
        "text": "关于译本",
        "link": "/about"
    }
],
    sidebar: [
    {
        "text": "第一卷 · 在斯万家那边",
        "collapsed": false,
        "items": [
            {
                "text": "第一部 贡布雷 · 一",
                "link": "/vol01/v01_u01"
            },
            {
                "text": "第一部 贡布雷 · 二",
                "link": "/vol01/v01_u02"
            },
            {
                "text": "第二部 斯万之恋",
                "link": "/vol01/v01_u03"
            },
            {
                "text": "第三部 地方的名称：名称",
                "link": "/vol01/v01_u04"
            }
        ]
    }
],
    socialLinks: [
      { icon: 'github', link: 'https://github.com/Minsecrus/proust' }
    ],
    search: {
      provider: 'local',
      options: {
        translations: {
          button: { buttonText: '检索全书', buttonAriaLabel: '检索全书' },
          modal: {
            noResultsText: '未找到匹配片段',
            resetButtonTitle: '清空检索词',
            footer: { selectText: '跳转', navigateText: '切换', closeText: '关闭' }
          }
        }
      }
    },
    docFooter: {
      prev: '上一节',
      next: '下一节'
    },
    outline: {
      label: '本页导航'
    },
    returnToTopLabel: '回到顶部',
    sidebarMenuLabel: '全书目录',
    darkModeSwitchLabel: '外观主题',
    footer: {
      message: '基于 BeQ 公版法文底本与七星校勘补丁译成 · CC BY-NC-SA 4.0 非商业开源',
      copyright: '更新于 2026-12-12'
    }
  }
})
