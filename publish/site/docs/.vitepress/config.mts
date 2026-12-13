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
        "text": "全书附录",
        "link": "/appendix/characters"
    },
    {
        "text": "关于",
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
    },
    {
        "text": "第二卷 · 在花季少女倩影下",
        "collapsed": true,
        "items": [
            {
                "text": "第一部 在斯万夫人周围",
                "link": "/vol02/v02_u01"
            },
            {
                "text": "第二部 地方的名称：地方",
                "link": "/vol02/v02_u02"
            }
        ]
    },
    {
        "text": "第三卷 · 盖尔芒特那边",
        "collapsed": true,
        "items": [
            {
                "text": "第一部",
                "link": "/vol03/v03_u01"
            },
            {
                "text": "第二部",
                "link": "/vol03/v03_u02"
            },
            {
                "text": "第二部 · 第一章",
                "link": "/vol03/v03_u03"
            },
            {
                "text": "第二部 · 第二章",
                "link": "/vol03/v03_u04"
            },
            {
                "text": "第三部",
                "link": "/vol03/v03_u05"
            }
        ]
    },
    {
        "text": "第四卷 · 所多玛和蛾摩拉",
        "collapsed": true,
        "items": [
            {
                "text": "第一部",
                "link": "/vol04/v04_u01"
            },
            {
                "text": "第二部 · 第一章",
                "link": "/vol04/v04_u02"
            },
            {
                "text": "第二部 · 第一章 · 心灵的间歇",
                "link": "/vol04/v04_u03"
            },
            {
                "text": "第二部 · 第二章",
                "link": "/vol04/v04_u04"
            },
            {
                "text": "第二部 · 第三章",
                "link": "/vol04/v04_u05"
            },
            {
                "text": "第二部 · 第四章",
                "link": "/vol04/v04_u06"
            }
        ]
    },
    {
        "text": "第五卷 · 女囚",
        "collapsed": true,
        "items": [
            {
                "text": "第一章",
                "link": "/vol05/v05_u01"
            },
            {
                "text": "第二章",
                "link": "/vol05/v05_u02"
            },
            {
                "text": "第三章",
                "link": "/vol05/v05_u03"
            }
        ]
    },
    {
        "text": "第六卷 · 失踪的阿尔贝蒂娜",
        "collapsed": true,
        "items": [
            {
                "text": "第一章 悲伤与遗忘",
                "link": "/vol06/v06_u01"
            },
            {
                "text": "第二章 福什维尔小姐",
                "link": "/vol06/v06_u02"
            },
            {
                "text": "第三章 威尼斯小住",
                "link": "/vol06/v06_u03"
            },
            {
                "text": "第四章 罗贝尔·德·圣卢的新面貌",
                "link": "/vol06/v06_u04"
            }
        ]
    },
    {
        "text": "第七卷 · 重现的时光",
        "collapsed": true,
        "items": [
            {
                "text": "第一章 坦松维尔",
                "link": "/vol07/v07_u01"
            },
            {
                "text": "第二章 战争期间的夏吕斯先生",
                "link": "/vol07/v07_u02"
            },
            {
                "text": "第三章 盖尔芒特亲王妃家的午后聚会",
                "link": "/vol07/v07_u03"
            }
        ]
    },
    {
        "text": "全书附录",
        "collapsed": false,
        "items": [
            {
                "text": "附录一 · 主要人物志与称谓演变",
                "link": "/appendix/characters"
            },
            {
                "text": "附录二 · 人物关系图谱",
                "link": "/appendix/graphs"
            },
            {
                "text": "附录三 · 全书实体名称索引",
                "link": "/appendix/entities"
            },
            {
                "text": "附录四 · 叙事结构与时间线索",
                "link": "/appendix/timeline"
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
      message: 'CC BY-NC-SA 4.0'
    }
  }
})
